"""Question-aware temporal reranking and evidence diversification."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from enum import Enum
from typing import List, Sequence, TypeVar


class QuestionIntent(str, Enum):
    LOCAL = "local"
    EARLY = "early"
    LATE = "late"
    GLOBAL = "global"
    SEQUENCE = "sequence"


_T = TypeVar("_T")


@dataclass
class RankedCandidate:
    item: object
    score: float


class TemporalCandidateReranker:
    """Rerank coarse FAISS hits with question intent and temporal structure.

    The reranker is deterministic and therefore usable before a learned
    cross-encoder checkpoint exists. It suppresses near-duplicate windows,
    boosts candidates supported by nearby evidence, and selects temporally
    diverse evidence for summary/list questions.
    """

    EARLY_PATTERN = re.compile(r"最先|首先|一开始|开头|起初|first|begin(?:ning)?|initially", re.I)
    LATE_PATTERN = re.compile(r"最后|最终|结果|结尾|后来|finally|last|result|ending", re.I)
    GLOBAL_PATTERN = re.compile(
        r"总结|概括|主要内容|哪些|列举|分别|整体|主题|all|list|summari[sz]e|overview|main points",
        re.I,
    )
    SEQUENCE_PATTERN = re.compile(
        r"过程|顺序|先.*后|如何变化|步骤|接着|然后|before|after|sequence|process|steps?",
        re.I,
    )

    def __init__(
        self,
        support_radius_seconds: float = 6.0,
        base_weight: float = 0.82,
        support_weight: float = 0.13,
        intent_weight: float = 0.05,
        diversity_strength: float = 0.12,
    ):
        self.support_radius_seconds = max(float(support_radius_seconds), 1e-3)
        self.base_weight = base_weight
        self.support_weight = support_weight
        self.intent_weight = intent_weight
        self.diversity_strength = diversity_strength

    def classify_intent(self, question: str) -> QuestionIntent:
        if self.SEQUENCE_PATTERN.search(question):
            return QuestionIntent.SEQUENCE
        if self.EARLY_PATTERN.search(question):
            return QuestionIntent.EARLY
        if self.LATE_PATTERN.search(question):
            return QuestionIntent.LATE
        if self.GLOBAL_PATTERN.search(question):
            return QuestionIntent.GLOBAL
        return QuestionIntent.LOCAL

    def _intent_prior(self, timestamp: float, duration: float, intent: QuestionIntent) -> float:
        position = min(max(timestamp / max(duration, 1e-6), 0.0), 1.0)
        if intent is QuestionIntent.EARLY:
            return 1.0 - position
        if intent is QuestionIntent.LATE:
            return position
        # Global and sequence questions should not collapse to video boundaries.
        if intent in (QuestionIntent.GLOBAL, QuestionIntent.SEQUENCE):
            return 1.0 - abs(position - 0.5)
        return 0.5

    def rerank(
        self,
        candidates: Sequence[_T],
        question: str,
        video_duration: float,
        top_k: int,
    ) -> List[_T]:
        if top_k <= 0 or not candidates:
            return []
        intent = self.classify_intent(question)
        ranked: List[RankedCandidate] = []
        for candidate in candidates:
            timestamp = float(getattr(candidate, "timestamp"))
            similarity = float(getattr(candidate, "similarity"))
            nearby = [
                float(getattr(other, "similarity"))
                * math.exp(
                    -abs(float(getattr(other, "timestamp")) - timestamp)
                    / self.support_radius_seconds
                )
                for other in candidates
                if other is not candidate
                and abs(float(getattr(other, "timestamp")) - timestamp)
                <= self.support_radius_seconds
            ]
            support = max(nearby, default=0.0)
            prior = self._intent_prior(timestamp, video_duration, intent)
            score = (
                self.base_weight * similarity
                + self.support_weight * support
                + self.intent_weight * prior
            )
            ranked.append(RankedCandidate(candidate, score))
        ranked.sort(key=lambda x: x.score, reverse=True)

        selected: List[RankedCandidate] = []
        pool = ranked[:]
        while pool and len(selected) < top_k:
            best = max(
                pool,
                key=lambda x: x.score - self._redundancy_penalty(x, selected, intent),
            )
            selected.append(best)
            pool.remove(best)

        # Sequence questions are consumed chronologically by the answer model;
        # other intents retain relevance order.
        if intent is QuestionIntent.SEQUENCE:
            selected.sort(key=lambda x: float(getattr(x.item, "timestamp")))
        for entry in selected:
            # Preserve a calibrated score for downstream confidence calculation.
            setattr(entry.item, "similarity", min(max(entry.score, 0.0), 1.0))
        return [entry.item for entry in selected]

    def _redundancy_penalty(
        self,
        candidate: RankedCandidate,
        selected: Sequence[RankedCandidate],
        intent: QuestionIntent,
    ) -> float:
        if not selected:
            return 0.0
        timestamp = float(getattr(candidate.item, "timestamp"))
        closeness = max(
            math.exp(
                -abs(timestamp - float(getattr(entry.item, "timestamp")))
                / self.support_radius_seconds
            )
            for entry in selected
        )
        strength = self.diversity_strength
        if intent in (QuestionIntent.GLOBAL, QuestionIntent.SEQUENCE):
            strength *= 2.0
        return strength * closeness
