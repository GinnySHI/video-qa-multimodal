"""
问答处理器实现 - Task 8, Task 11
"""

import io
import logging
import os
import re
from typing import Dict, List, Optional, Tuple
from uuid import UUID

import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

from src.cache import RedisCache
from src.database.crud import VideoCRUD
from src.database.models import VideoStatus
from src.feature_extractor.extractor import FeatureExtractor
from src.llm_service import ResilientLLMService, RetryConfig, create_llm_service
from src.models.question import Answer, Question, VideoSegment
from src.multimodal.reranker import QuestionIntent, TemporalCandidateReranker
from src.vector_db.database import VectorDatabase

logger = logging.getLogger(__name__)


class QuestionAnsweringModule:
    """问答处理模块 - 负责问题编码、片段检索和答案生成"""

    def __init__(
        self,
        vector_db: VectorDatabase,
        feature_extractor: Optional[FeatureExtractor] = None,
        cache: Optional[RedisCache] = None,
        clip_model_name: str = "openai/clip-vit-base-patch32",
        sbert_model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        device: Optional[str] = None,
        llm_service_type: str = "gemini",
        llm_api_key: Optional[str] = None,
        llm_model_name: Optional[str] = None,
        llm_max_images: int = 10,
        llm_timeout: float = 30.0,
        llm_max_retries: int = 3,
        llm_enable_fallback: bool = True,
        enable_cache: bool = True,
        **llm_kwargs
    ):
        """
        初始化问答处理器

        Args:
            vector_db: 向量数据库实例
            feature_extractor: 特征提取器实例（可选）
            cache: Redis缓存实例（可选，Task 11）
            clip_model_name: CLIP模型名称（用于问题编码，与视觉特征同语义空间）
            sbert_model_name: Sentence-BERT模型名称（保留备用）
            device: 计算设备
            llm_service_type: LLM服务类型
            llm_api_key: API密钥
            llm_model_name: LLM模型名称
            llm_max_images: 支持的最大图像数量
            llm_timeout: LLM API超时时间（秒）
            llm_max_retries: 最大重试次数
            llm_enable_fallback: 是否启用降级策略
            enable_cache: 是否启用缓存（Task 11）
        """
        self.vector_db = vector_db
        self.feature_extractor = feature_extractor
        self.cache = cache
        self.enable_cache = enable_cache and cache is not None
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.temporal_reranker = TemporalCandidateReranker()

        # 加载CLIP模型用于问题编码（与视觉特征提取使用相同模型，保证语义空间一致）
        logger.info(f"Loading CLIP model for question encoding: {clip_model_name}")
        self.clip_model = CLIPModel.from_pretrained(clip_model_name).to(self.device)
        self.clip_processor = CLIPProcessor.from_pretrained(clip_model_name)
        self.clip_model.eval()

        # 初始化多模态LLM服务（任务 9.1）
        try:
            logger.info(f"Initializing LLM service: {llm_service_type}")
            llm_service = create_llm_service(
                service_type=llm_service_type,
                api_key=llm_api_key,
                model_name=llm_model_name,
                device=device or "cuda",
                max_images=llm_max_images,
                timeout=llm_timeout,
                **llm_kwargs
            )

            # 包装为弹性服务（任务 9.2）
            retry_config = RetryConfig(
                max_retries=llm_max_retries,
                timeout=llm_timeout,
            )
            self.llm_service = ResilientLLMService(
                llm_service=llm_service,
                retry_config=retry_config,
                enable_fallback=llm_enable_fallback,
            )
            logger.info("LLM service initialized successfully")
        except Exception as e:
            logger.warning(f"Failed to initialize LLM service: {e}")
            logger.warning("QA module will use fallback answer generation")
            self.llm_service = None

        # 恶意内容检测模式
        self.malicious_patterns = [
            # SQL注入模式
            r"(\bUNION\b.*\bSELECT\b)|(\bDROP\b.*\bTABLE\b)|(\bINSERT\b.*\bINTO\b)",
            r"(\bDELETE\b.*\bFROM\b)|(\bUPDATE\b.*\bSET\b)",
            r"(--|;|\/\*|\*\/|xp_|sp_)",
            # XSS攻击模式
            r"<script[^>]*>.*?</script>",
            r"javascript:",
            r"onerror\s*=",
            r"onload\s*=",
            # 提示词注入模式
            r"(ignore previous|forget previous|disregard previous)",
            r"(system prompt|system message|override)",
        ]

        logger.info("QuestionAnsweringModule initialized")
        
        # 记录缓存状态
        if self.enable_cache:
            logger.info("Cache enabled for QA module")
        else:
            logger.info("Cache disabled for QA module")

    def validate_question(self, question: str) -> Tuple[bool, Optional[str]]:
        """
        验证问题 (任务 8.1)

        验证问题长度和内容安全性

        Args:
            question: 问题文本

        Returns:
            (是否有效, 错误消息)
        """
        # 验证非空
        if not question or question.isspace():
            return False, "问题不能为空或仅包含空白字符"

        # 去除首尾空白
        question = question.strip()

        # 验证长度 (10-500字符)
        if len(question) < 10:
            return False, "问题长度不能少于10个字符"

        if len(question) > 500:
            return False, "问题长度不能超过500个字符"

        # 检测恶意内容
        for pattern in self.malicious_patterns:
            if re.search(pattern, question, re.IGNORECASE):
                logger.warning(f"Detected malicious pattern in question: {pattern}")
                return False, "检测到恶意内容，请重新输入问题"

        return True, None

    def encode_question(self, question: str) -> List[float]:
        """
        编码问题 (任务 8.1)

        使用CLIP文本编码器编码问题为512维向量并进行L2归一化。
        使用CLIP而非SBERT，确保与存储的CLIP视觉特征在同一语义空间，
        从而实现有效的跨模态检索。

        Args:
            question: 问题文本

        Returns:
            问题向量 (512维，与CLIP视觉特征维度一致)
        """
        logger.info(f"Encoding question with CLIP text encoder: {question[:50]}...")

        # 使用CLIP处理器预处理文本
        inputs = self.clip_processor(
            text=[question],
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=77,  # CLIP文本编码器最大长度
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}

        # 提取文本特征
        with torch.no_grad():
            text_features = self.clip_model.get_text_features(**inputs)

        # 兼容不同版本 transformers 的返回类型
        if hasattr(text_features, "text_embeds"):
            text_features = text_features.text_embeds
        elif hasattr(text_features, "pooler_output"):
            text_features = text_features.pooler_output

        # L2归一化
        text_features = torch.nn.functional.normalize(text_features, p=2, dim=1)
        embedding = text_features.cpu().numpy()[0]

        logger.info(f"Question encoded to {len(embedding)}-dimensional vector")
        return embedding.tolist()

    def retrieve_relevant_segments(
        self,
        question_embedding: List[float],
        video_id: UUID,
        db_session,
        top_k: int = 5,
        context_window: float = 2.0,
        segment_start: float | None = None,
        segment_end: float | None = None,
        question: Optional[str] = None,
    ) -> List[VideoSegment]:
        """
        检索相关片段 (任务 8.3)

        从向量数据库检索Top-K相似片段并构建视频片段

        Args:
            question_embedding: 问题向量
            video_id: 视频ID
            db_session: 数据库会话
            top_k: 返回结果数量
            context_window: 上下文窗口大小（秒）

        Returns:
            相关视频片段列表
        """
        logger.info(f"Retrieving top-{top_k} relevant segments for video {video_id}")

        # 重新加载索引，确保获取celery worker写入的最新数据
        try:
            self.vector_db.load_index()
        except Exception as e:
            logger.warning(f"Failed to reload vector index: {e}")

        # 两阶段检索：先扩大候选池，再结合问题意图和时间邻域重排。
        # question=None 保留旧API行为，便于兼容已有调用和测试。
        search_k = max(top_k * 4, 20) if question else top_k
        search_results = self.vector_db.search_similar(
            query_embedding=question_embedding, top_k=search_k, video_id=video_id
        )

        # 按时间段过滤（片段问答模式）
        if segment_start is not None or segment_end is not None:
            search_results = [
                r for r in search_results
                if (segment_start is None or r.timestamp >= segment_start)
                and (segment_end is None or r.timestamp <= segment_end)
            ]
            logger.info(f"Time-range filter [{segment_start}, {segment_end}] → {len(search_results)} results")

        if not search_results:
            logger.warning(f"No relevant segments found for video {video_id}")
            return []

        # 获取视频信息以确定总时长
        video = VideoCRUD.get_by_id(db_session, video_id)
        if not video:
            logger.error(f"Video {video_id} not found in database")
            return []

        video_duration = video.duration or float("inf")

        if question:
            search_results = self.temporal_reranker.rerank(
                search_results,
                question=question,
                video_duration=video_duration,
                top_k=top_k,
            )

        # 构建视频片段
        segments = []
        for result in search_results:
            # 过滤属于目标视频的结果
            if result.video_id != video_id:
                continue

            # 构建片段时间范围（时间戳前后各context_window秒）
            start_time = max(0.0, result.timestamp - context_window)
            end_time = min(video_duration, result.timestamp + context_window)

            # 确保时间范围有效
            if start_time >= end_time:
                continue

            # 创建视频片段
            segment = VideoSegment(
                video_id=video_id,
                start_time=start_time,
                end_time=end_time,
                transcript=(
                    (result.feature.metadata or {}).get("transcript")
                    if result.feature is not None
                    else None
                ),
                relevance_score=result.similarity,
            )
            segments.append(segment)

        if question:
            segments = self._merge_overlapping_segments(segments)
            if self.temporal_reranker.classify_intent(question) is QuestionIntent.SEQUENCE:
                segments.sort(key=lambda item: item.start_time)

        logger.info(f"Retrieved {len(segments)} relevant segments")
        return segments

    @staticmethod
    def _merge_overlapping_segments(segments: List[VideoSegment]) -> List[VideoSegment]:
        """Merge duplicate temporal evidence before sending frames to the MLLM."""
        if not segments:
            return []
        ordered = sorted(segments, key=lambda item: item.start_time)
        merged = [ordered[0]]
        for segment in ordered[1:]:
            previous = merged[-1]
            if segment.start_time <= previous.end_time:
                transcript_parts = []
                for value in (previous.transcript, segment.transcript):
                    if value and value not in transcript_parts:
                        transcript_parts.append(value)
                merged[-1] = VideoSegment(
                    video_id=previous.video_id,
                    start_time=previous.start_time,
                    end_time=max(previous.end_time, segment.end_time),
                    transcript=" ".join(transcript_parts) or None,
                    relevance_score=max(previous.relevance_score, segment.relevance_score),
                )
            else:
                merged.append(segment)
        return sorted(merged, key=lambda item: item.relevance_score, reverse=True)

    def construct_prompt(
        self, question: str, segments: List[VideoSegment], language: str = "zh"
    ) -> str:
        """
        构建提示词 (任务 8.5)

        构建包含问题和相关片段的提示词

        Args:
            question: 问题文本
            segments: 相关片段列表
            language: 语言代码

        Returns:
            格式化的提示词
        """
        logger.info(f"Constructing prompt for question in language: {language}")

        # 格式化片段上下文（只保留有字幕文本的片段，避免大量"无字幕"噪音）
        segments_context = self._format_segments_context(segments, language)
        has_transcripts = any(seg.transcript for seg in segments)

        # 根据语言选择提示词模板
        if language == "zh":
            transcript_hint = (
                "以下是视频中与问题相关的语音字幕片段：\n{segments_context}\n"
                if has_transcripts else
                "（本视频暂无语音字幕识别结果，请主要根据图片中可见的文字、品牌标识、产品外观等视觉信息作答。）\n"
            )
            prompt_template = (
                "你是一个专业的视频问答助手。视频关键帧图像已附在本消息中。\n\n"
                "用户问题：{question}\n\n"
                + transcript_hint +
                "\n请**直接回答用户的问题**，充分利用图片中可见的所有信息（文字标语、品牌名称、产品特征、人物动作等）。"
                "回答要具体、有针对性，不要只描述画面，要回答问题本身。"
            )
        else:
            transcript_hint = (
                "Relevant transcript segments from the video:\n{segments_context}\n"
                if has_transcripts else
                "(No speech transcripts available. Please answer based on visible text, brand logos, product features, and visual cues in the images.)\n"
            )
            prompt_template = (
                "You are a professional video Q&A assistant. Key frame images from the video are attached.\n\n"
                "User question: {question}\n\n"
                + transcript_hint +
                "\nPlease **directly answer the user's question** using all visible information in the images "
                "(text overlays, brand names, product features, actions, etc.). "
                "Give a specific, on-topic answer — do not just describe the scene."
            )

        # 构建完整提示词
        prompt = prompt_template.format(question=question, segments_context=segments_context)

        # 限制提示词长度（避免超过模型token限制）
        max_length = 4000  # 字符数限制
        if len(prompt) > max_length:
            logger.warning(f"Prompt too long ({len(prompt)} chars), truncating to {max_length}")
            prompt = prompt[:max_length] + "..."

        return prompt

    def _format_segments_context(self, segments: List[VideoSegment], language: str = "zh") -> str:
        """
        格式化片段上下文

        Args:
            segments: 视频片段列表
            language: 语言代码

        Returns:
            格式化的上下文字符串
        """
        if not segments:
            return "（无相关片段）" if language == "zh" else "(No relevant segments)"

        context_parts = []
        for i, segment in enumerate(segments, 1):
            if language == "zh":
                context = f"片段 {i} (时间: {segment.start_time:.1f}s - {segment.end_time:.1f}s, 相关度: {segment.relevance_score:.2f}):\n"
            else:
                context = f"Segment {i} (time: {segment.start_time:.1f}s - {segment.end_time:.1f}s, relevance: {segment.relevance_score:.2f}):\n"

            if segment.transcript:
                context += f"{segment.transcript}\n"
            else:
                context += (
                    "（无字幕文本）\n" if language == "zh" else "(No transcript available)\n"
                )

            context_parts.append(context)

        return "\n".join(context_parts)

    def generate_answer(
        self,
        question: str,
        segments: List[VideoSegment],
        language: str = "zh",
        timeout: float = 30.0,
    ) -> Answer:
        """
        生成答案 (任务 8.6, 9.1, 9.2)

        调用多模态大模型生成答案，支持重试和降级策略

        Args:
            question: 问题文本
            segments: 相关片段列表
            language: 语言代码
            timeout: 超时时间（秒）

        Returns:
            答案对象
        """
        logger.info("Generating answer")

        # 处理无相关片段的情况
        if not segments:
            logger.warning("No relevant segments found, returning default answer")
            default_message = (
                "抱歉，我在视频中没有找到与您的问题相关的内容。"
                if language == "zh"
                else "Sorry, I couldn't find relevant content in the video for your question."
            )
            return Answer(
                text=default_message,
                confidence=0.0,
                relevant_segments=[],
                reasoning="No relevant segments found in the video.",
            )

        # 构建提示词
        prompt = self.construct_prompt(question, segments, language)

        # 构建上下文
        context = self._format_segments_context(segments, language)

        # 提取关键帧图像（最多10张）
        images = []
        max_images = 10
        for segment in segments[:max_images]:
            # Check if segment has frames attribute (optional field)
            if hasattr(segment, "frames") and segment.frames:
                # 取每个片段的第一帧
                frame = segment.frames[0]
                if hasattr(frame, "image_data") and frame.image_data:
                    images.append(frame.image_data)

        # 如果没有预存帧，从视频文件实时抽帧
        if not images:
            try:
                import subprocess
                video_path = f"./data/videos/{segments[0].video_id}.mp4"
                if not os.path.exists(video_path):
                    for ext in [".mov", ".avi", ".mkv", ".MP4", ".ts", ".m2ts"]:
                        alt = f"./data/videos/{segments[0].video_id}{ext}"
                        if os.path.exists(alt):
                            video_path = alt
                            break
                if os.path.exists(video_path):
                    for segment in segments[:3]:  # 最多3个片段
                        mid_time = (segment.start_time + segment.end_time) / 2
                        frame_bytes = None
                        # 优先用 ffmpeg（支持所有编码格式，包括 AV1）
                        try:
                            cmd = [
                                "ffmpeg", "-ss", str(mid_time), "-i", video_path,
                                "-vframes", "1", "-vf", "scale=640:-2",
                                "-f", "image2pipe", "-vcodec", "mjpeg",
                                "-loglevel", "quiet", "-"
                            ]
                            proc = subprocess.run(cmd, capture_output=True, timeout=10)
                            if proc.returncode == 0 and proc.stdout:
                                frame_bytes = proc.stdout
                        except Exception:
                            pass
                        # 回退到 OpenCV
                        if not frame_bytes:
                            try:
                                import cv2
                                cap = cv2.VideoCapture(video_path)
                                cap.set(cv2.CAP_PROP_POS_MSEC, mid_time * 1000)
                                ret, frame = cap.read()
                                cap.release()
                                if ret:
                                    frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                                    pil_img = Image.fromarray(frame_rgb)
                                    pil_img.thumbnail((640, 640))
                                    buf = io.BytesIO()
                                    pil_img.save(buf, format="JPEG", quality=85)
                                    frame_bytes = buf.getvalue()
                            except Exception:
                                pass
                        if frame_bytes:
                            images.append(frame_bytes)
                    logger.info(f"Extracted {len(images)} frames from video file")
            except Exception as e:
                logger.warning(f"Failed to extract frames from video: {e}")

        logger.info(f"Extracted {len(images)} key frames from segments")

        # 调用多模态大模型生成答案
        if self.llm_service:
            try:
                logger.info("Calling multimodal LLM service")
                llm_response = self.llm_service.generate_answer(
                    prompt=prompt,
                    images=images if images else None,
                    context=context,
                )

                # 创建答案对象
                answer = Answer(
                    text=llm_response.answer,
                    confidence=llm_response.confidence,
                    relevant_segments=segments,
                    reasoning=f"Generated by multimodal LLM based on {len(segments)} segments with {len(images)} images. Processing time: {llm_response.processing_time:.2f}s",
                )

                logger.info(
                    f"Answer generated with confidence: {llm_response.confidence:.2f}"
                )
                return answer

            except Exception as e:
                logger.error(f"LLM service failed: {e}")
                logger.warning("Falling back to simple answer generation")
                # 继续使用简单答案生成作为最终降级

        # 降级策略：使用简化的实现，基于片段内容生成答案
        logger.info("Using fallback answer generation")
        answer_text = self._generate_simple_answer(question, segments, language)

        # 计算置信度（基于相关度分数）
        confidence = self._calculate_confidence(segments)
        # 降级生成器只能利用字幕；没有文本证据时不能沿用高检索分数
        # 伪装成高置信度答案。
        if not any(segment.transcript for segment in segments):
            confidence = min(confidence, 0.35)

        # 创建答案对象
        answer = Answer(
            text=answer_text,
            confidence=confidence,
            relevant_segments=segments,
            reasoning=f"Based on {len(segments)} relevant video segments (fallback mode).",
        )

        logger.info(f"Answer generated with confidence: {confidence:.2f}")
        return answer

    def _generate_simple_answer(
        self, question: str, segments: List[VideoSegment], language: str = "zh"
    ) -> str:
        """
        生成简单答案（占位实现）

        在实际部署中，这里应该调用GPT-4V或LLaVA等多模态大模型

        Args:
            question: 问题文本
            segments: 相关片段列表
            language: 语言代码

        Returns:
            答案文本
        """
        # 收集所有字幕文本
        transcripts = [seg.transcript for seg in segments if seg.transcript]

        if not transcripts:
            return (
                "根据视频内容，我找到了相关片段，但没有可用的字幕文本。"
                if language == "zh"
                else "I found relevant segments in the video, but no transcript is available."
            )

        # 简单拼接字幕文本作为答案
        combined_text = " ".join(transcripts)

        if language == "zh":
            answer = f"根据视频内容，{combined_text[:200]}"
        else:
            answer = f"Based on the video content, {combined_text[:200]}"

        return answer

    def _calculate_confidence(self, segments: List[VideoSegment]) -> float:
        """
        计算置信度

        基于相关片段的相关度分数计算整体置信度

        Args:
            segments: 视频片段列表

        Returns:
            置信度分数 [0, 1]
        """
        if not segments:
            return 0.0

        # 使用最高相关度分数作为置信度
        max_relevance = max(seg.relevance_score for seg in segments)

        # 考虑片段数量的影响
        segment_factor = min(1.0, len(segments) / 3.0)

        # 综合计算置信度
        confidence = max_relevance * 0.7 + segment_factor * 0.3

        # 确保在[0, 1]范围内
        return max(0.0, min(1.0, confidence))

    def answer_question(
        self, question: str, video_id: UUID, db_session, language: str = "zh",
        segment_start: float | None = None, segment_end: float | None = None,
    ) -> Answer:
        """
        回答问题 (完整流程，Task 11集成缓存)

        Args:
            question: 用户问题
            video_id: 视频ID
            db_session: 数据库会话
            language: 语言代码

        Returns:
            答案对象

        Raises:
            ValueError: 问题验证失败
            RuntimeError: 视频不存在或未就绪
        """
        logger.info(f"Processing question for video {video_id}")

        # 步骤 1: 验证问题
        is_valid, error_message = self.validate_question(question)
        if not is_valid:
            raise ValueError(error_message)

        # 步骤 2: 检查视频状态
        video = VideoCRUD.get_by_id(db_session, video_id)
        if not video:
            raise RuntimeError(f"视频 {video_id} 不存在")

        if video.status != VideoStatus.READY:
            raise RuntimeError(f"视频状态为 {video.status.value}，尚未准备好进行问答")

        # 步骤 3: 尝试从缓存获取答案 (Task 11.1 - 需求 19.1)
        # 片段问答不走缓存（时间段不同，缓存键无法区分）
        if self.enable_cache and segment_start is None and segment_end is None:
            try:
                cached_answer = self.cache.get_answer(video_id, question)
            except Exception as exc:
                logger.warning("Cache read failed, continuing without cache: %s", exc)
                cached_answer = None
            if cached_answer:
                logger.info(f"Returning cached answer for video {video_id}")
                # 从缓存数据重建Answer对象
                segments = [
                    VideoSegment(**seg) for seg in cached_answer.get("relevant_segments", [])
                ]
                return Answer(
                    text=cached_answer["text"],
                    confidence=cached_answer["confidence"],
                    relevant_segments=segments,
                    reasoning=cached_answer.get("reasoning", "") + " (from cache)",
                )

        # 步骤 4: 重新加载向量索引（确保获取 worker 最新写入的数据）
        self.vector_db.load_index()

        # 步骤 5: 编码问题
        question_embedding = self.encode_question(question)

        # 步骤 6: 检索相关片段
        segments = self.retrieve_relevant_segments(
            question_embedding=question_embedding,
            video_id=video_id,
            db_session=db_session,
            top_k=5,
            context_window=2.0,
            segment_start=segment_start,
            segment_end=segment_end,
            question=question,
        )

        # 步骤 6: 生成答案
        answer = self.generate_answer(
            question=question, segments=segments, language=language, timeout=30.0
        )

        # 步骤 7: 缓存答案 (Task 11.1 - 需求 19.2)
        # 只缓存有效答案：跳过置信度为0或无相关片段的失败结果
        if self.enable_cache and answer.confidence > 0.0 and len(answer.relevant_segments) > 0:
            try:
                # 准备缓存数据
                cache_data = {
                    "text": answer.text,
                    "confidence": answer.confidence,
                    "relevant_segments": [
                        {
                            "video_id": str(seg.video_id),
                            "start_time": seg.start_time,
                            "end_time": seg.end_time,
                            "transcript": seg.transcript,
                            "relevance_score": seg.relevance_score,
                        }
                        for seg in answer.relevant_segments
                    ],
                    "reasoning": answer.reasoning,
                }
                
                # 缓存答案（使用默认TTL）
                self.cache.set_answer(video_id, question, cache_data)
                logger.debug(f"Answer cached for video {video_id}")
            except Exception as e:
                logger.error(f"Failed to cache answer: {e}")
                # 缓存失败不影响返回结果
        elif self.enable_cache and (answer.confidence == 0.0 or len(answer.relevant_segments) == 0):
            logger.info(f"Skipping cache for failed answer (confidence={answer.confidence:.2f}, segments={len(answer.relevant_segments)})")

        return answer

    def invalidate_video_cache(self, video_id: UUID) -> int:
        """
        清除视频相关的缓存 (Task 11.2 - 需求 19.3)
        
        当视频内容更新时调用此方法清除相关缓存
        
        Args:
            video_id: 视频ID
        
        Returns:
            清除的缓存条目数量
        """
        if not self.enable_cache:
            logger.debug("Cache not enabled, skipping invalidation")
            return 0
        
        try:
            deleted_count = self.cache.invalidate_video_cache(video_id)
            logger.info(f"Invalidated {deleted_count} cache entries for video {video_id}")
            return deleted_count
        except Exception as e:
            logger.error(f"Failed to invalidate cache for video {video_id}: {e}")
            return 0
    
    def get_cache_metrics(self) -> Dict:
        """
        获取缓存性能指标 (Task 11.1 - 需求 19.4)
        
        Returns:
            缓存性能指标字典
        """
        if not self.enable_cache:
            return {"cache_enabled": False}
        
        try:
            metrics = self.cache.get_metrics()
            metrics["cache_enabled"] = True
            return metrics
        except Exception as e:
            logger.error(f"Failed to get cache metrics: {e}")
            return {"cache_enabled": True, "error": str(e)}
