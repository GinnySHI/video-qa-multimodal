"""
多模态特征提取器实现
"""

import io
import logging
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch
from PIL import Image
from sentence_transformers import SentenceTransformer
from transformers import (
    CLIPModel,
    CLIPProcessor,
    WhisperForConditionalGeneration,
    WhisperProcessor,
)

from src.models.feature import FeatureVector, Modality
from src.models.preprocessing import AudioData, Frame, Subtitle
from src.multimodal.fusion import (
    MODALITIES,
    AlignedGatedFusion,
    MultimodalTemporalFusion,
    build_temporal_windows,
)

logger = logging.getLogger(__name__)


class FeatureExtractor:
    """多模态特征提取模块 - 负责视觉、音频和文本特征提取"""

    def __init__(
        self,
        clip_model_name: str = "openai/clip-vit-base-patch32",
        whisper_model_name: str = "openai/whisper-base",
        sbert_model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        device: Optional[str] = None,
        text_embedding_space: str = "clip",
        fusion_mode: str = "aligned_gated",
        fusion_checkpoint: Optional[str] = None,
        temporal_radius_windows: int = 1,
    ):
        """
        初始化特征提取器

        Args:
            clip_model_name: CLIP模型名称
            whisper_model_name: Whisper模型名称
            sbert_model_name: Sentence-BERT模型名称
            device: 计算设备 (cuda/cpu)
            text_embedding_space: ``clip`` 将字幕放入与问题/图像相同的语义空间；
                ``sbert`` 仅用于旧实验兼容，不应直接与CLIP向量相加
            fusion_mode: ``aligned_gated``（免训练冷启动）或 ``learned``
            fusion_checkpoint: 训练好的时序融合网络checkpoint路径
            temporal_radius_windows: 冷启动局部时序注意力的邻域半径
        """
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.text_embedding_space = text_embedding_space.lower()
        self.fusion_mode = fusion_mode.lower()
        logger.info(f"Initializing FeatureExtractor on device: {self.device}")

        # 加载CLIP模型用于视觉特征提取
        logger.info(f"Loading CLIP model: {clip_model_name}")
        self.clip_model = CLIPModel.from_pretrained(clip_model_name).to(self.device)
        self.clip_processor = CLIPProcessor.from_pretrained(clip_model_name)
        self.clip_model.eval()

        # 加载Whisper模型（可选，传 None 则跳过）
        if whisper_model_name:
            logger.info(f"Loading Whisper model: {whisper_model_name}")
            # ConditionalGeneration同时暴露Whisper编码器和generate接口；旧代码使用
            # WhisperModel基类，实际上没有generate，导致ASR文本一直为空。
            self.whisper_model = WhisperForConditionalGeneration.from_pretrained(
                whisper_model_name
            ).to(self.device)
            self.whisper_processor = WhisperProcessor.from_pretrained(whisper_model_name)
            self.whisper_model.eval()
        else:
            self.whisper_model = None
            self.whisper_processor = None

        if self.text_embedding_space not in {"clip", "sbert"}:
            raise ValueError("text_embedding_space must be 'clip' or 'sbert'")

        # SBERT只为旧消融实验保留；生产路径用CLIP文本塔保证可直接跨模态检索。
        if self.text_embedding_space == "sbert" and sbert_model_name:
            logger.info(f"Loading Sentence-BERT model: {sbert_model_name}")
            self.sbert_model = SentenceTransformer(sbert_model_name, device=self.device)
        else:
            self.sbert_model = None

        self.aligned_fusion = AlignedGatedFusion(
            output_dim=int(getattr(self.clip_model.config, "projection_dim", 512)),
            temporal_radius=temporal_radius_windows,
        )
        self.learned_fusion: Optional[MultimodalTemporalFusion] = None
        if self.fusion_mode == "learned":
            if not fusion_checkpoint:
                raise ValueError("fusion_checkpoint is required when fusion_mode='learned'")
            self.learned_fusion = self._load_fusion_checkpoint(fusion_checkpoint)
        elif self.fusion_mode != "aligned_gated":
            raise ValueError("fusion_mode must be 'aligned_gated' or 'learned'")

    def _load_fusion_checkpoint(self, checkpoint_path: str) -> MultimodalTemporalFusion:
        """Load a trained fusion model and reject incomplete/random checkpoints."""
        path = Path(checkpoint_path)
        if not path.is_file():
            raise FileNotFoundError(f"fusion checkpoint not found: {path}")
        checkpoint = torch.load(path, map_location=self.device, weights_only=False)
        config = checkpoint.get("model_config", {})
        model = MultimodalTemporalFusion(
            input_dims=config.get("input_dims", {name: 512 for name in MODALITIES}),
            output_dim=config.get("output_dim", 512),
            hidden_dim=config.get("hidden_dim", 768),
            num_heads=config.get("num_heads", 8),
            cross_modal_layers=config.get("cross_modal_layers", 1),
            temporal_layers=config.get("temporal_layers", 2),
            dropout=config.get("dropout", 0.1),
            use_cross_modal=config.get("use_cross_modal", True),
            use_temporal=config.get("use_temporal", True),
            gate_mode=config.get("gate_mode", "learned"),
        ).to(self.device)
        state = checkpoint.get("model_state_dict", checkpoint.get("state_dict"))
        if not state:
            raise ValueError("checkpoint does not contain model_state_dict")
        model.load_state_dict(state)
        trained_modalities = tuple(checkpoint.get("trained_modalities", MODALITIES))
        invalid_modalities = set(trained_modalities) - set(MODALITIES)
        if invalid_modalities:
            raise ValueError(
                f"checkpoint contains unknown trained modalities: {sorted(invalid_modalities)}"
            )
        model.trained_modalities = trained_modalities
        model.eval()
        logger.info("Loaded learned temporal fusion checkpoint from %s", path)
        return model

    def _encode_clip_texts(self, texts: List[str]) -> np.ndarray:
        """Encode text in exactly the same space used by images and questions."""
        if not texts:
            return np.empty((0, self.aligned_fusion.output_dim), dtype=np.float32)
        inputs = self.clip_processor(
            text=texts,
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=77,
        )
        inputs = {key: value.to(self.device) for key, value in inputs.items()}
        with torch.no_grad():
            features = self.clip_model.get_text_features(**inputs)
        if hasattr(features, "text_embeds"):
            features = features.text_embeds
        elif hasattr(features, "pooler_output"):
            features = features.pooler_output
        features = torch.nn.functional.normalize(features, p=2, dim=1)
        return features.cpu().numpy().astype(np.float32)

    def extract_visual_features(self, frames: List[Frame], video_id) -> List[FeatureVector]:
        """
        提取视觉特征 (任务 5.1)

        使用CLIP模型提取视觉特征向量，并进行L2归一化

        Args:
            frames: 视频帧列表
            video_id: 视频ID

        Returns:
            视觉特征向量列表
        """
        if not frames:
            logger.warning("No frames provided for visual feature extraction")
            return []

        logger.info(f"Extracting visual features from {len(frames)} frames")
        features = []

        # 批量处理帧以提高效率
        batch_size = 32
        for i in range(0, len(frames), batch_size):
            batch_frames = frames[i : i + batch_size]

            # 准备图像数据
            images = []
            for frame in batch_frames:
                # 将帧数据转换为PIL Image
                if isinstance(frame.image_data, np.ndarray):
                    image = Image.fromarray(frame.image_data)
                elif isinstance(frame.image_data, bytes):
                    image = Image.open(io.BytesIO(frame.image_data))
                else:
                    image = frame.image_data
                images.append(image)

            # 使用CLIP处理器预处理图像
            inputs = self.clip_processor(images=images, return_tensors="pt", padding=True)
            inputs = {k: v.to(self.device) for k, v in inputs.items()}

# 提取特征
            with torch.no_grad():
                image_features = self.clip_model.get_image_features(**inputs)

            # L2归一化（兼容不同版本transformers的返回类型）
            if hasattr(image_features, "image_embeds"):
                image_features = image_features.image_embeds
            elif hasattr(image_features, "pooler_output"):
                image_features = image_features.pooler_output
            image_features = torch.nn.functional.normalize(image_features, p=2, dim=1)
            # # 提取特征
            # with torch.no_grad():
            #     image_features = self.clip_model.get_image_features(**inputs)

            # # L2归一化
            # #image_features = torch.nn.functional.normalize(image_features, p=2, dim=1)
            # # 正确：先取出 pooler_output 或 last_hidden_state
            # image_features = image_features.pooler_output  # 或者 .last_hidden_state[:, 0, :]
            # image_features = torch.nn.functional.normalize(image_features, p=2, dim=1)
            # # 转换为numpy并创建FeatureVector对象
            image_features_np = image_features.cpu().numpy()

            for j, frame in enumerate(batch_frames):
                feature_vector = FeatureVector(
                    video_id=video_id,
                    timestamp=frame.timestamp,
                    embedding=image_features_np[j].tolist(),
                    modality=Modality.VISUAL,
                    metadata={"frame_index": str(frame.frame_index)},
                )
                features.append(feature_vector)

        logger.info(f"Extracted {len(features)} visual features")
        return features

    def extract_audio_features(
        self, audio_data: AudioData, video_id
    ) -> Tuple[List[FeatureVector], str]:
        """
        提取音频特征 (任务 5.3)

        使用Whisper模型提取音频特征向量和转录文本，并进行L2归一化

        Args:
            audio_data: 音频数据
            video_id: 视频ID

        Returns:
            (音频特征向量列表, 转录文本)
        """
        if not audio_data or not audio_data.audio_segments:
            logger.warning("No audio data provided for audio feature extraction")
            return [], ""

        logger.info(f"Extracting audio features from {len(audio_data.audio_segments)} segments")
        features = []
        transcripts = []

        for segment in audio_data.audio_segments:
            # 将 PCM bytes 转换为 float32 numpy 数组（Whisper 要求）
            if segment.audio_array:
                pcm = np.asarray(segment.audio_array, dtype=np.float32)
            else:
                pcm = (
                    np.frombuffer(segment.audio_data, dtype=np.int16).astype(np.float32)
                    / 32768.0
                )
            inputs = self.whisper_processor(
                pcm,
                sampling_rate=audio_data.sample_rate,
                return_tensors="pt",
            )
            inputs = {k: v.to(self.device) for k, v in inputs.items()}

            # 提取特征
            with torch.no_grad():
                # 获取编码器输出作为音频特征
                encoder_inputs = {
                    key: value
                    for key, value in inputs.items()
                    if key in {"input_features", "attention_mask"}
                }
                encoder_outputs = self.whisper_model.get_encoder()(**encoder_inputs)
                # 使用最后一层的平均池化作为特征
                audio_feature = encoder_outputs.last_hidden_state.mean(dim=1)

            # L2归一化
            audio_feature = torch.nn.functional.normalize(audio_feature, p=2, dim=1)

            # 转换为numpy
            audio_feature_np = audio_feature.cpu().numpy()[0]

            transcription = ""
            try:
                with torch.no_grad():
                    generated_ids = self.whisper_model.generate(**inputs)
                    transcription = self.whisper_processor.batch_decode(
                        generated_ids, skip_special_tokens=True
                    )[0].strip()
            except Exception as exc:
                logger.warning("Whisper decoding failed for one segment: %s", exc)

            # Speech semantics are retrieved through the same CLIP text space as
            # the question. The raw Whisper encoder vector remains useful to the
            # trainable projector, but must not be added directly to CLIP vectors.
            if transcription:
                transcripts.append(transcription)
                if self.fusion_mode == "learned":
                    embedding = audio_feature_np
                    encoder_kind = "whisper_acoustic"
                    aligned = "false"
                else:
                    embedding = self._encode_clip_texts([transcription])[0]
                    encoder_kind = "whisper_asr+clip_text"
                    aligned = "true"
            else:
                embedding = audio_feature_np
                encoder_kind = "whisper_acoustic"
                aligned = "false"

            features.append(
                FeatureVector(
                    video_id=video_id,
                    timestamp=segment.start_time,
                    embedding=embedding.tolist(),
                    modality=Modality.AUDIO,
                    metadata={
                        "duration": str(segment.end_time - segment.start_time),
                        "start_time": str(segment.start_time),
                        "end_time": str(segment.end_time),
                        "transcript": transcription,
                        "encoder": encoder_kind,
                        "shared_space_aligned": aligned,
                    },
                )
            )

        full_transcript = " ".join(transcripts)
        logger.info(f"Extracted {len(features)} audio features with transcription")
        return features, full_transcript

    def extract_text_features(self, subtitles: List[Subtitle], video_id) -> List[FeatureVector]:
        """
        提取文本特征 (任务 5.5)

        默认使用CLIP文本塔将字幕编码到与问题、视觉相同的共享空间。
        SBERT模式只为复现实验保留，需配合可学习投影器使用。

        Args:
            subtitles: 字幕列表
            video_id: 视频ID

        Returns:
            文本特征向量列表
        """
        if not subtitles:
            logger.warning("No subtitles provided for text feature extraction")
            return []

        logger.info(f"Extracting text features from {len(subtitles)} subtitles")
        features = []

        # 批量处理文本
        texts = [subtitle.text for subtitle in subtitles]

        if self.text_embedding_space == "clip":
            embeddings = self._encode_clip_texts(texts)
            encoder_name = "clip_text"
            aligned = "true"
        else:
            if self.sbert_model is None:
                raise RuntimeError("SBERT model is not initialized")
            embeddings = self.sbert_model.encode(
                texts,
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            encoder_name = "sbert"
            aligned = "false"

        # 创建FeatureVector对象
        for i, subtitle in enumerate(subtitles):
            feature_vector = FeatureVector(
                video_id=video_id,
                timestamp=subtitle.start_time,
                embedding=embeddings[i].tolist(),
                modality=Modality.TEXT,
                metadata={
                    "start_time": str(subtitle.start_time),
                    "end_time": str(subtitle.end_time),
                    "text": subtitle.text,
                    "encoder": encoder_name,
                    "shared_space_aligned": aligned,
                },
            )
            features.append(feature_vector)

        logger.info(f"Extracted {len(features)} text features")
        return features

    def fuse_features(
        self,
        visual_features: List[FeatureVector],
        audio_features: List[FeatureVector],
        text_features: List[FeatureVector],
        video_id,
        window_size: float = 2.0,
    ) -> List[FeatureVector]:
        """
        融合多模态特征 (任务 5.7)

        将视觉、音频和文本按时间窗口对齐，使用质量门控和局部时序注意力融合。
        冷启动模式只融合共享语义空间中的向量；训练模式则通过模态投影器、
        跨模态注意力与时序Transformer学习融合。

        Args:
            visual_features: 视觉特征列表
            audio_features: 音频特征列表
            text_features: 文本特征列表
            video_id: 视频ID
            window_size: 时间窗口大小（秒）

        Returns:
            融合后的多模态特征列表
        """
        logger.info("Fusing multimodal features")

        modality_features = {
            "visual": visual_features,
            "audio": audio_features,
            "text": text_features,
        }
        all_timestamps = {
            feature.timestamp
            for values in modality_features.values()
            for feature in values
        }

        if not all_timestamps:
            logger.warning("No features to fuse")
            return []

        time_windows = build_temporal_windows(all_timestamps, window_size)

        logger.info(f"Created {len(time_windows)} time windows")

        window_data = []
        for window_start, window_end, window_center in time_windows:
            grouped = {
                name: [
                    feature
                    for feature in values
                    if window_start <= feature.timestamp < window_end
                ]
                for name, values in modality_features.items()
            }
            if not any(grouped.values()):
                continue
            window_data.append((window_start, window_end, window_center, grouped))

        if self.learned_fusion is not None:
            return self._fuse_with_learned_model(window_data, video_id)

        fuser = getattr(
            self,
            "aligned_fusion",
            AlignedGatedFusion(output_dim=512),
        )
        local_embeddings: List[np.ndarray] = []
        local_weights: List[Dict[str, float]] = []
        active_windows = []
        for window in window_data:
            _, _, _, grouped = window
            averages = {
                name: self._average_embeddings(values) if values else None
                for name, values in grouped.items()
            }
            reliability = {
                name: self._estimate_modality_reliability(name, values)
                for name, values in grouped.items()
            }
            # An untranscribed acoustic vector is not CLIP-aligned. Keep it out
            # of the cold-start semantic index; learned mode can project it.
            if grouped["audio"] and not any(
                (feature.metadata or {}).get("shared_space_aligned") == "true"
                for feature in grouped["audio"]
            ):
                averages["audio"] = None
                reliability["audio"] = 0.0
            if not any(value is not None for value in averages.values()):
                logger.debug("Skipping window containing only unaligned acoustic features")
                continue
            embedding, weights = fuser.fuse_window(averages, reliability)
            active_windows.append(window)
            local_embeddings.append(embedding)
            local_weights.append(weights)

        if not local_embeddings:
            logger.warning("No shared-space features available for cold-start fusion")
            return []
        contextual_embeddings = fuser.contextualize(local_embeddings)
        fused_features = []
        for (window_start, window_end, window_center, grouped), embedding, weights in zip(
            active_windows, contextual_embeddings, local_weights
        ):
            fused_features.append(
                FeatureVector(
                    video_id=video_id,
                    timestamp=window_center,
                    embedding=embedding.tolist(),
                    modality=Modality.MULTIMODAL,
                    metadata={
                        "window_start": str(window_start),
                        "window_end": str(window_end),
                        "visual_weight": str(weights["visual"]),
                        "audio_weight": str(weights["audio"]),
                        "text_weight": str(weights["text"]),
                        "fusion_mode": "aligned_gated_temporal",
                        "visual_tokens": str(len(grouped["visual"])),
                        "audio_tokens": str(len(grouped["audio"])),
                        "text_tokens": str(len(grouped["text"])),
                        "transcript": self._window_transcript(grouped),
                    },
                )
            )

        logger.info(f"Created {len(fused_features)} fused features")
        return fused_features

    def _estimate_modality_reliability(
        self, modality: str, features: List[FeatureVector]
    ) -> float:
        if not features:
            return 0.0
        embeddings = np.asarray([feature.embedding for feature in features], dtype=np.float32)
        normalized = embeddings / (np.linalg.norm(embeddings, axis=1, keepdims=True) + 1e-8)
        centroid = normalized.mean(axis=0)
        consistency = float(np.clip((normalized @ centroid).mean(), 0.0, 1.0))
        coverage = min(1.0, 0.55 + 0.15 * math.log1p(len(features)))
        if modality == "audio":
            aligned = any(
                (feature.metadata or {}).get("shared_space_aligned") == "true"
                for feature in features
            )
            semantic_quality = 0.9 if aligned else 0.1
        elif modality == "text":
            char_count = sum(len((feature.metadata or {}).get("text", "")) for feature in features)
            semantic_quality = min(1.0, 0.45 + math.log1p(char_count) / 8.0)
        else:
            semantic_quality = 0.85
        return float(np.clip(0.45 * consistency + 0.25 * coverage + 0.30 * semantic_quality, 0.05, 1.0))

    def _fuse_with_learned_model(self, window_data, video_id) -> List[FeatureVector]:
        """Run the checkpointed cross-modal and temporal fusion network."""
        if self.learned_fusion is None:
            raise RuntimeError("learned fusion model is not initialized")

        feature_tensors: Dict[str, torch.Tensor] = {}
        masks = []
        qualities = []
        for _, _, _, grouped in window_data:
            masks.append([bool(grouped[name]) for name in MODALITIES])
            qualities.append(
                [
                    [
                        math.log1p(len(grouped[name])),
                        self._within_window_consistency(grouped[name]),
                        self._estimate_modality_reliability(name, grouped[name]),
                    ]
                    for name in MODALITIES
                ]
            )

        for name in MODALITIES:
            input_dim = int(
                self.learned_fusion.projectors[name].net[0].normalized_shape[0]
            )
            rows = []
            for _, _, _, grouped in window_data:
                average = self._average_embeddings(grouped[name])
                if average is None:
                    rows.append(np.zeros(input_dim, dtype=np.float32))
                elif len(average) != input_dim:
                    raise ValueError(
                        f"checkpoint expects {name} dim={input_dim}, got {len(average)}"
                    )
                else:
                    rows.append(average.astype(np.float32))
            feature_tensors[name] = torch.from_numpy(np.stack(rows)).unsqueeze(0).to(self.device)

        mask_tensor = torch.tensor(masks, dtype=torch.bool, device=self.device).unsqueeze(0)
        trained_modalities = set(
            getattr(self.learned_fusion, "trained_modalities", MODALITIES)
        )
        for modality_index, modality in enumerate(MODALITIES):
            if modality not in trained_modalities:
                mask_tensor[..., modality_index] = False
        if not mask_tensor.any(dim=-1).all():
            raise ValueError(
                "checkpoint-trained modalities are absent in at least one temporal window"
            )
        quality_tensor = torch.tensor(
            qualities, dtype=torch.float32, device=self.device
        ).unsqueeze(0)
        timestamps = torch.tensor(
            [[window[2] for window in window_data]],
            dtype=torch.float32,
            device=self.device,
        )
        with torch.no_grad():
            output = self.learned_fusion(
                feature_tensors,
                modality_mask=mask_tensor,
                timestamps=timestamps,
                quality=quality_tensor,
            )
        embeddings = output.embeddings[0].cpu().numpy()
        gates = output.gates[0].cpu().numpy()

        result = []
        for index, (window_start, window_end, window_center, grouped) in enumerate(window_data):
            result.append(
                FeatureVector(
                    video_id=video_id,
                    timestamp=window_center,
                    embedding=embeddings[index].tolist(),
                    modality=Modality.MULTIMODAL,
                    metadata={
                        "window_start": str(window_start),
                        "window_end": str(window_end),
                        "visual_weight": str(float(gates[index, 0])),
                        "audio_weight": str(float(gates[index, 1])),
                        "text_weight": str(float(gates[index, 2])),
                        "fusion_mode": "learned_cross_modal_temporal",
                        "visual_tokens": str(len(grouped["visual"])),
                        "audio_tokens": str(len(grouped["audio"])),
                        "text_tokens": str(len(grouped["text"])),
                        "transcript": self._window_transcript(grouped),
                    },
                )
            )
        return result

    def _within_window_consistency(self, features: List[FeatureVector]) -> float:
        if not features:
            return 0.0
        embeddings = np.asarray([feature.embedding for feature in features], dtype=np.float32)
        embeddings /= np.linalg.norm(embeddings, axis=1, keepdims=True) + 1e-8
        centroid = embeddings.mean(axis=0)
        return float(np.clip((embeddings @ centroid).mean(), 0.0, 1.0))

    def _window_transcript(self, grouped: Dict[str, List[FeatureVector]]) -> str:
        texts: List[str] = []
        for feature in grouped.get("text", []):
            value = (feature.metadata or {}).get("text", "").strip()
            if value and value not in texts:
                texts.append(value)
        for feature in grouped.get("audio", []):
            value = (feature.metadata or {}).get("transcript", "").strip()
            if value and value not in texts:
                texts.append(value)
        return " ".join(texts)

    def _average_embeddings(self, features: List[FeatureVector]) -> Optional[np.ndarray]:
        """计算特征向量的平均值"""
        if not features:
            return None

        embeddings = np.array([f.embedding for f in features])
        return np.mean(embeddings, axis=0)

    def _calculate_attention_weights(
        self,
        visual_emb: Optional[np.ndarray],
        audio_emb: Optional[np.ndarray],
        text_emb: Optional[np.ndarray],
    ) -> Dict[str, float]:
        """
        计算注意力权重

        如果某个模态缺失，权重设为0
        所有权重和为1.0
        """
        # 简单的均匀权重策略（可以改进为基于注意力机制）
        available_modalities = []
        if visual_emb is not None:
            available_modalities.append("visual")
        if audio_emb is not None:
            available_modalities.append("audio")
        if text_emb is not None:
            available_modalities.append("text")

        if not available_modalities:
            return {"visual": 0.0, "audio": 0.0, "text": 0.0}

        # 均匀分配权重
        weight = 1.0 / len(available_modalities)
        weights = {
            "visual": weight if visual_emb is not None else 0.0,
            "audio": weight if audio_emb is not None else 0.0,
            "text": weight if text_emb is not None else 0.0,
        }

        return weights

    def _weighted_fusion(
        self,
        visual_emb: Optional[np.ndarray],
        audio_emb: Optional[np.ndarray],
        text_emb: Optional[np.ndarray],
        weights: Dict[str, float],
    ) -> np.ndarray:
        """旧API兼容层；生产融合路径不再调用此函数。

        相同维度时正常加权；异构维度时使用连续插值而不是零填充。
        该插值只为旧测试/实验兼容，跨空间语义对齐应使用可学习投影器。
        """
        # 确定目标维度（使用最大维度）
        dims = []
        if visual_emb is not None:
            dims.append(len(visual_emb))
        if audio_emb is not None:
            dims.append(len(audio_emb))
        if text_emb is not None:
            dims.append(len(text_emb))

        target_dim = max(dims) if dims else 512

        fused = np.zeros(target_dim, dtype=np.float32)
        for name, embedding in (
            ("visual", visual_emb),
            ("audio", audio_emb),
            ("text", text_emb),
        ):
            if embedding is None:
                continue
            embedding = np.asarray(embedding, dtype=np.float32)
            if len(embedding) != target_dim:
                old_axis = np.linspace(0.0, 1.0, len(embedding), dtype=np.float32)
                new_axis = np.linspace(0.0, 1.0, target_dim, dtype=np.float32)
                embedding = np.interp(new_axis, old_axis, embedding).astype(np.float32)
            fused += weights[name] * embedding

        return fused
