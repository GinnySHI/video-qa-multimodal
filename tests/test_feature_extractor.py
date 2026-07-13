"""
测试多模态特征提取模块
"""

import numpy as np
import pytest
import torch
from PIL import Image

from src.feature_extractor.extractor import FeatureExtractor
from src.models.feature import Modality
from src.models.preprocessing import AudioData, AudioSegment, Frame, Subtitle


@pytest.fixture(scope="module")
def feature_extractor():
    """创建特征提取器实例"""
    return FeatureExtractor()


@pytest.fixture
def sample_frames():
    """创建示例视频帧"""
    frames = []
    for i in range(5):
        # 创建随机图像数据
        image_array = np.random.randint(0, 255, (224, 224, 3), dtype=np.uint8)
        frame = Frame(
            timestamp=float(i),
            image_data=image_array,
            frame_index=i
        )
        frames.append(frame)
    return frames


@pytest.fixture
def sample_audio_data():
    """创建示例音频数据"""
    # 创建16kHz采样率的1秒音频
    sample_rate = 16000
    audio_array = np.random.randn(sample_rate).astype(np.float32).tolist()
    
    segment = AudioSegment(
        start_time=0.0,
        end_time=1.0,
        audio_data=b"dummy_audio_data",
        audio_array=audio_array
    )
    
    return AudioData(
        sample_rate=sample_rate,
        audio_segments=[segment]
    )


@pytest.fixture
def sample_subtitles():
    """创建示例字幕"""
    return [
        Subtitle(start_time=0.0, end_time=2.0, text="这是第一段字幕"),
        Subtitle(start_time=2.0, end_time=4.0, text="这是第二段字幕"),
        Subtitle(start_time=4.0, end_time=6.0, text="这是第三段字幕"),
    ]


class TestVisualFeatureExtraction:
    """测试视觉特征提取 (任务 5.1)"""
    
    def test_extract_visual_features_basic(self, feature_extractor, sample_frames):
        """测试基本的视觉特征提取"""
        from uuid import uuid4
        video_id = uuid4()
        
        features = feature_extractor.extract_visual_features(sample_frames, video_id)
        
        # 验证返回的特征数量
        assert len(features) == len(sample_frames)
        
        # 验证每个特征的属性
        for i, feature in enumerate(features):
            assert feature.video_id == video_id
            assert feature.timestamp == sample_frames[i].timestamp
            assert feature.modality == Modality.VISUAL
            assert isinstance(feature.embedding, list)
            assert len(feature.embedding) == 512  # CLIP ViT-B/32 输出512维
    
    def test_visual_features_normalized(self, feature_extractor, sample_frames):
        """测试视觉特征是否进行了L2归一化 (需求 3.4)"""
        from uuid import uuid4
        video_id = uuid4()
        
        features = feature_extractor.extract_visual_features(sample_frames, video_id)
        
        for feature in features:
            embedding = np.array(feature.embedding)
            norm = np.linalg.norm(embedding)
            # 验证L2范数接近1（误差小于1e-6）
            assert abs(norm - 1.0) < 1e-6
    
    def test_visual_features_idempotent(self, feature_extractor, sample_frames):
        """测试特征提取的幂等性 (需求 3.5)"""
        from uuid import uuid4
        video_id = uuid4()
        
        # 提取两次特征
        features1 = feature_extractor.extract_visual_features(sample_frames[:1], video_id)
        features2 = feature_extractor.extract_visual_features(sample_frames[:1], video_id)
        
        # 验证两次提取的特征相同（误差小于1e-5）
        emb1 = np.array(features1[0].embedding)
        emb2 = np.array(features2[0].embedding)
        diff = np.abs(emb1 - emb2)
        assert np.all(diff < 1e-5)
    
    def test_visual_features_timestamp_consistency(self, feature_extractor, sample_frames):
        """测试特征时间戳与原始帧一致 (需求 3.6)"""
        from uuid import uuid4
        video_id = uuid4()
        
        features = feature_extractor.extract_visual_features(sample_frames, video_id)
        
        for i, feature in enumerate(features):
            assert feature.timestamp == sample_frames[i].timestamp
    
    def test_empty_frames(self, feature_extractor):
        """测试空帧列表"""
        from uuid import uuid4
        video_id = uuid4()
        
        features = feature_extractor.extract_visual_features([], video_id)
        assert len(features) == 0


class TestAudioFeatureExtraction:
    """测试音频特征提取 (任务 5.3)"""
    
    def test_extract_audio_features_basic(self, feature_extractor, sample_audio_data):
        """测试基本的音频特征提取"""
        from uuid import uuid4
        video_id = uuid4()
        
        features, transcript = feature_extractor.extract_audio_features(sample_audio_data, video_id)
        
        # 验证返回的特征数量
        assert len(features) == len(sample_audio_data.audio_segments)
        
        # 验证特征属性
        for feature in features:
            assert feature.video_id == video_id
            assert feature.modality == Modality.AUDIO
            assert isinstance(feature.embedding, list)
            assert len(feature.embedding) == 512  # Whisper base 输出512维
        
        # 验证转录文本
        assert isinstance(transcript, str)
    
    def test_audio_features_normalized(self, feature_extractor, sample_audio_data):
        """测试音频特征是否进行了L2归一化 (需求 3.4)"""
        from uuid import uuid4
        video_id = uuid4()
        
        features, _ = feature_extractor.extract_audio_features(sample_audio_data, video_id)
        
        for feature in features:
            embedding = np.array(feature.embedding)
            norm = np.linalg.norm(embedding)
            # 验证L2范数接近1（误差小于1e-6）
            assert abs(norm - 1.0) < 1e-6
    
    def test_empty_audio_data(self, feature_extractor):
        """测试空音频数据"""
        from uuid import uuid4
        video_id = uuid4()
        
        empty_audio = AudioData(sample_rate=16000, audio_segments=[])
        features, transcript = feature_extractor.extract_audio_features(empty_audio, video_id)
        
        assert len(features) == 0
        assert transcript == ""


class TestTextFeatureExtraction:
    """测试文本特征提取 (任务 5.5)"""
    
    def test_extract_text_features_basic(self, feature_extractor, sample_subtitles):
        """测试基本的文本特征提取"""
        from uuid import uuid4
        video_id = uuid4()
        
        features = feature_extractor.extract_text_features(sample_subtitles, video_id)
        
        # 验证返回的特征数量
        assert len(features) == len(sample_subtitles)
        
        # 验证特征属性
        for i, feature in enumerate(features):
            assert feature.video_id == video_id
            assert feature.timestamp == sample_subtitles[i].start_time
            assert feature.modality == Modality.TEXT
            assert isinstance(feature.embedding, list)
            assert len(feature.embedding) == 512  # CLIP共享图文检索空间
    
    def test_text_features_normalized(self, feature_extractor, sample_subtitles):
        """测试文本特征是否进行了L2归一化 (需求 3.4)"""
        from uuid import uuid4
        video_id = uuid4()
        
        features = feature_extractor.extract_text_features(sample_subtitles, video_id)
        
        for feature in features:
            embedding = np.array(feature.embedding)
            norm = np.linalg.norm(embedding)
            # 验证L2范数接近1（误差小于1e-6）
            assert abs(norm - 1.0) < 1e-6
    
    def test_empty_subtitles(self, feature_extractor):
        """测试空字幕列表"""
        from uuid import uuid4
        video_id = uuid4()
        
        features = feature_extractor.extract_text_features([], video_id)
        assert len(features) == 0


class TestMultimodalFeatureFusion:
    """测试多模态特征融合 (任务 5.7)"""
    
    def test_fuse_features_basic(self, feature_extractor, sample_frames, sample_audio_data, sample_subtitles):
        """测试基本的特征融合"""
        from uuid import uuid4
        video_id = uuid4()
        
        # 提取各模态特征
        visual_features = feature_extractor.extract_visual_features(sample_frames, video_id)
        audio_features, _ = feature_extractor.extract_audio_features(sample_audio_data, video_id)
        text_features = feature_extractor.extract_text_features(sample_subtitles, video_id)
        
        # 融合特征
        fused_features = feature_extractor.fuse_features(
            visual_features, audio_features, text_features, video_id, window_size=2.0
        )
        
        # 验证融合特征
        assert len(fused_features) > 0
        
        for feature in fused_features:
            assert feature.video_id == video_id
            assert feature.modality == Modality.MULTIMODAL
            assert isinstance(feature.embedding, list)
    
    def test_fused_features_normalized(self, feature_extractor, sample_frames, sample_audio_data, sample_subtitles):
        """测试融合特征是否进行了L2归一化 (需求 4.4)"""
        from uuid import uuid4
        video_id = uuid4()
        
        visual_features = feature_extractor.extract_visual_features(sample_frames, video_id)
        audio_features, _ = feature_extractor.extract_audio_features(sample_audio_data, video_id)
        text_features = feature_extractor.extract_text_features(sample_subtitles, video_id)
        
        fused_features = feature_extractor.fuse_features(
            visual_features, audio_features, text_features, video_id
        )
        
        for feature in fused_features:
            embedding = np.array(feature.embedding)
            norm = np.linalg.norm(embedding)
            # 验证L2范数接近1（误差小于1e-6）
            assert abs(norm - 1.0) < 1e-6
    
    def test_modality_weights_sum_to_one(self, feature_extractor, sample_frames, sample_audio_data, sample_subtitles):
        """测试模态权重和为1 (需求 4.2)"""
        from uuid import uuid4
        video_id = uuid4()
        
        visual_features = feature_extractor.extract_visual_features(sample_frames, video_id)
        audio_features, _ = feature_extractor.extract_audio_features(sample_audio_data, video_id)
        text_features = feature_extractor.extract_text_features(sample_subtitles, video_id)
        
        fused_features = feature_extractor.fuse_features(
            visual_features, audio_features, text_features, video_id
        )
        
        for feature in fused_features:
            visual_weight = float(feature.metadata["visual_weight"])
            audio_weight = float(feature.metadata["audio_weight"])
            text_weight = float(feature.metadata["text_weight"])
            
            weight_sum = visual_weight + audio_weight + text_weight
            # 验证权重和为1（误差小于1e-6）
            assert abs(weight_sum - 1.0) < 1e-6
    
    def test_missing_modality_weight_zero(self, feature_extractor, sample_frames):
        """测试缺失模态的权重为0 (需求 4.3)"""
        from uuid import uuid4
        video_id = uuid4()
        
        # 只提供视觉特征
        visual_features = feature_extractor.extract_visual_features(sample_frames, video_id)
        
        fused_features = feature_extractor.fuse_features(
            visual_features, [], [], video_id
        )
        
        for feature in fused_features:
            visual_weight = float(feature.metadata["visual_weight"])
            audio_weight = float(feature.metadata["audio_weight"])
            text_weight = float(feature.metadata["text_weight"])
            
            # 验证只有视觉权重非零
            assert visual_weight > 0
            assert audio_weight == 0.0
            assert text_weight == 0.0
    
    def test_time_window_alignment(self, feature_extractor, sample_frames):
        """测试时间窗口对齐 (需求 4.1)"""
        from uuid import uuid4
        video_id = uuid4()
        
        visual_features = feature_extractor.extract_visual_features(sample_frames, video_id)
        
        window_size = 2.0
        fused_features = feature_extractor.fuse_features(
            visual_features, [], [], video_id, window_size=window_size
        )
        
        # 验证时间窗口
        for feature in fused_features:
            window_start = float(feature.metadata["window_start"])
            window_end = float(feature.metadata["window_end"])
            
            # 验证窗口大小
            assert abs((window_end - window_start) - window_size) < 1e-6
            
            # 验证时间戳在窗口中心
            expected_center = (window_start + window_end) / 2
            assert abs(feature.timestamp - expected_center) < 1e-6


class TestFeatureExtractorIntegration:
    """集成测试"""
    
    def test_full_pipeline(self, feature_extractor, sample_frames, sample_audio_data, sample_subtitles):
        """测试完整的特征提取流程"""
        from uuid import uuid4
        video_id = uuid4()
        
        # 提取所有模态特征
        visual_features = feature_extractor.extract_visual_features(sample_frames, video_id)
        audio_features, transcript = feature_extractor.extract_audio_features(sample_audio_data, video_id)
        text_features = feature_extractor.extract_text_features(sample_subtitles, video_id)
        
        # 验证所有特征都已提取
        assert len(visual_features) > 0
        assert len(audio_features) > 0
        assert len(text_features) > 0
        assert len(transcript) >= 0
        
        # 融合特征
        fused_features = feature_extractor.fuse_features(
            visual_features, audio_features, text_features, video_id
        )
        
        # 验证融合特征
        assert len(fused_features) > 0
        
        # 验证所有特征都属于同一视频
        all_features = visual_features + audio_features + text_features + fused_features
        for feature in all_features:
            assert feature.video_id == video_id
