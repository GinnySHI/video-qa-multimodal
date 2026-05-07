"""
多模态特征提取器实现
"""

import io
import logging
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch
from PIL import Image
from sentence_transformers import SentenceTransformer
from transformers import CLIPModel, CLIPProcessor, WhisperModel, WhisperProcessor

from src.models.feature import FeatureVector, Modality
from src.models.preprocessing import AudioData, Frame, Subtitle

logger = logging.getLogger(__name__)


class FeatureExtractor:
    """多模态特征提取模块 - 负责视觉、音频和文本特征提取"""

    def __init__(
        self,
        clip_model_name: str = "openai/clip-vit-base-patch32",
        whisper_model_name: str = "openai/whisper-base",
        sbert_model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        device: Optional[str] = None,
    ):
        """
        初始化特征提取器

        Args:
            clip_model_name: CLIP模型名称
            whisper_model_name: Whisper模型名称
            sbert_model_name: Sentence-BERT模型名称
            device: 计算设备 (cuda/cpu)
        """
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        logger.info(f"Initializing FeatureExtractor on device: {self.device}")

        # 加载CLIP模型用于视觉特征提取
        logger.info(f"Loading CLIP model: {clip_model_name}")
        self.clip_model = CLIPModel.from_pretrained(clip_model_name).to(self.device)
        self.clip_processor = CLIPProcessor.from_pretrained(clip_model_name)
        self.clip_model.eval()

        # 加载Whisper模型（可选，传 None 则跳过）
        if whisper_model_name:
            logger.info(f"Loading Whisper model: {whisper_model_name}")
            self.whisper_model = WhisperModel.from_pretrained(whisper_model_name).to(self.device)
            self.whisper_processor = WhisperProcessor.from_pretrained(whisper_model_name)
            self.whisper_model.eval()
        else:
            self.whisper_model = None
            self.whisper_processor = None

        # 加载Sentence-BERT模型（可选，传 None 则跳过）
        if sbert_model_name:
            logger.info(f"Loading Sentence-BERT model: {sbert_model_name}")
            self.sbert_model = SentenceTransformer(sbert_model_name, device=self.device)
        else:
            self.sbert_model = None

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
            # 准备音频输入
            inputs = self.whisper_processor(
                segment.audio_array,
                sampling_rate=audio_data.sample_rate,
                return_tensors="pt",
            )
            inputs = {k: v.to(self.device) for k, v in inputs.items()}

            # 提取特征
            with torch.no_grad():
                # 获取编码器输出作为音频特征
                encoder_outputs = self.whisper_model.encoder(**inputs)
                # 使用最后一层的平均池化作为特征
                audio_feature = encoder_outputs.last_hidden_state.mean(dim=1)

            # L2归一化
            audio_feature = torch.nn.functional.normalize(audio_feature, p=2, dim=1)

            # 转换为numpy
            audio_feature_np = audio_feature.cpu().numpy()[0]

            # 创建FeatureVector对象
            feature_vector = FeatureVector(
                video_id=video_id,
                timestamp=segment.start_time,
                embedding=audio_feature_np.tolist(),
                modality=Modality.AUDIO,
                metadata={
                    "duration": str(segment.end_time - segment.start_time),
                    "start_time": str(segment.start_time),
                    "end_time": str(segment.end_time),
                },
            )
            features.append(feature_vector)

            # 获取转录文本
            with torch.no_grad():
                generated_ids = self.whisper_model.generate(**inputs)
                transcription = self.whisper_processor.batch_decode(
                    generated_ids, skip_special_tokens=True
                )[0]
                transcripts.append(transcription)

        full_transcript = " ".join(transcripts)
        logger.info(f"Extracted {len(features)} audio features with transcription")
        return features, full_transcript

    def extract_text_features(self, subtitles: List[Subtitle], video_id) -> List[FeatureVector]:
        """
        提取文本特征 (任务 5.5)

        使用Sentence-BERT模型提取文本特征向量，并进行L2归一化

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

        # 使用Sentence-BERT编码文本
        embeddings = self.sbert_model.encode(
            texts, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False
        )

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

        将视觉、音频和文本特征按时间窗口对齐并融合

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

        # 获取所有时间戳
        all_timestamps = set()
        for feature in visual_features + audio_features + text_features:
            all_timestamps.add(feature.timestamp)

        if not all_timestamps:
            logger.warning("No features to fuse")
            return []

        # 创建时间窗口
        min_time = min(all_timestamps)
        max_time = max(all_timestamps)
        time_windows = []
        current_time = min_time

        while current_time <= max_time:
            window_start = current_time
            window_end = current_time + window_size
            window_center = (window_start + window_end) / 2
            time_windows.append((window_start, window_end, window_center))
            current_time += window_size

        logger.info(f"Created {len(time_windows)} time windows")

        # 对每个时间窗口进行特征融合
        fused_features = []

        for window_start, window_end, window_center in time_windows:
            # 收集该时间窗口内的特征
            visual_in_window = [
                f for f in visual_features if window_start <= f.timestamp < window_end
            ]
            audio_in_window = [
                f for f in audio_features if window_start <= f.timestamp < window_end
            ]
            text_in_window = [f for f in text_features if window_start <= f.timestamp < window_end]

            # 计算每个模态的平均特征
            avg_visual = self._average_embeddings(visual_in_window) if visual_in_window else None
            avg_audio = self._average_embeddings(audio_in_window) if audio_in_window else None
            avg_text = self._average_embeddings(text_in_window) if text_in_window else None

            # 计算注意力权重
            weights = self._calculate_attention_weights(avg_visual, avg_audio, avg_text)

            # 加权融合
            fused_embedding = self._weighted_fusion(
                avg_visual, avg_audio, avg_text, weights
            )

            # L2归一化
            fused_embedding = fused_embedding / (np.linalg.norm(fused_embedding) + 1e-8)

            # 创建融合特征
            feature_vector = FeatureVector(
                video_id=video_id,
                timestamp=window_center,
                embedding=fused_embedding.tolist(),
                modality=Modality.MULTIMODAL,
                metadata={
                    "window_start": str(window_start),
                    "window_end": str(window_end),
                    "visual_weight": str(weights["visual"]),
                    "audio_weight": str(weights["audio"]),
                    "text_weight": str(weights["text"]),
                },
            )
            fused_features.append(feature_vector)

        logger.info(f"Created {len(fused_features)} fused features")
        return fused_features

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
        """
        加权融合特征向量

        将不同模态的特征向量按权重融合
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

        # 初始化融合向量
        fused = np.zeros(target_dim)

        # 加权求和
        if visual_emb is not None:
            # 如果维度不匹配，进行填充或截断
            if len(visual_emb) < target_dim:
                padded = np.pad(visual_emb, (0, target_dim - len(visual_emb)))
            else:
                padded = visual_emb[:target_dim]
            fused += weights["visual"] * padded

        if audio_emb is not None:
            if len(audio_emb) < target_dim:
                padded = np.pad(audio_emb, (0, target_dim - len(audio_emb)))
            else:
                padded = audio_emb[:target_dim]
            fused += weights["audio"] * padded

        if text_emb is not None:
            if len(text_emb) < target_dim:
                padded = np.pad(text_emb, (0, target_dim - len(text_emb)))
            else:
                padded = text_emb[:target_dim]
            fused += weights["text"] * padded

        return fused
