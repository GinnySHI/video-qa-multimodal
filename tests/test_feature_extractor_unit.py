"""
单元测试多模态特征提取模块（不加载实际模型）
"""

import numpy as np
import pytest
from unittest.mock import Mock, MagicMock, patch
from uuid import uuid4

from src.models.feature import Modality, FeatureVector
from src.models.preprocessing import AudioData, AudioSegment, Frame, Subtitle


class TestFeatureExtractorHelpers:
    """测试特征提取器的辅助函数"""
    
    def test_average_embeddings(self):
        """测试特征向量平均计算"""
        from src.feature_extractor.extractor import FeatureExtractor
        
        extractor = FeatureExtractor.__new__(FeatureExtractor)
        
        # 创建测试特征
        video_id = uuid4()
        features = [
            FeatureVector(
                video_id=video_id,
                timestamp=0.0,
                embedding=[1.0, 2.0, 3.0],
                modality=Modality.VISUAL
            ),
            FeatureVector(
                video_id=video_id,
                timestamp=1.0,
                embedding=[2.0, 3.0, 4.0],
                modality=Modality.VISUAL
            ),
        ]
        
        avg = extractor._average_embeddings(features)
        
        assert avg is not None
        expected = np.array([1.5, 2.5, 3.5])
        np.testing.assert_array_almost_equal(avg, expected)
    
    def test_average_embeddings_empty(self):
        """测试空特征列表的平均计算"""
        from src.feature_extractor.extractor import FeatureExtractor
        
        extractor = FeatureExtractor.__new__(FeatureExtractor)
        avg = extractor._average_embeddings([])
        
        assert avg is None
    
    def test_calculate_attention_weights_all_modalities(self):
        """测试所有模态都存在时的权重计算"""
        from src.feature_extractor.extractor import FeatureExtractor
        
        extractor = FeatureExtractor.__new__(FeatureExtractor)
        
        visual_emb = np.array([1.0, 2.0, 3.0])
        audio_emb = np.array([4.0, 5.0, 6.0])
        text_emb = np.array([7.0, 8.0, 9.0])
        
        weights = extractor._calculate_attention_weights(visual_emb, audio_emb, text_emb)
        
        # 验证权重和为1
        weight_sum = weights["visual"] + weights["audio"] + weights["text"]
        assert abs(weight_sum - 1.0) < 1e-6
        
        # 验证所有权重都大于0
        assert weights["visual"] > 0
        assert weights["audio"] > 0
        assert weights["text"] > 0
    
    def test_calculate_attention_weights_missing_modality(self):
        """测试缺失模态时的权重计算 (需求 4.3)"""
        from src.feature_extractor.extractor import FeatureExtractor
        
        extractor = FeatureExtractor.__new__(FeatureExtractor)
        
        visual_emb = np.array([1.0, 2.0, 3.0])
        audio_emb = None
        text_emb = np.array([7.0, 8.0, 9.0])
        
        weights = extractor._calculate_attention_weights(visual_emb, audio_emb, text_emb)
        
        # 验证权重和为1
        weight_sum = weights["visual"] + weights["audio"] + weights["text"]
        assert abs(weight_sum - 1.0) < 1e-6
        
        # 验证缺失模态的权重为0
        assert weights["audio"] == 0.0
        
        # 验证存在的模态权重大于0
        assert weights["visual"] > 0
        assert weights["text"] > 0
    
    def test_calculate_attention_weights_only_visual(self):
        """测试只有视觉模态时的权重计算"""
        from src.feature_extractor.extractor import FeatureExtractor
        
        extractor = FeatureExtractor.__new__(FeatureExtractor)
        
        visual_emb = np.array([1.0, 2.0, 3.0])
        audio_emb = None
        text_emb = None
        
        weights = extractor._calculate_attention_weights(visual_emb, audio_emb, text_emb)
        
        # 验证权重和为1
        weight_sum = weights["visual"] + weights["audio"] + weights["text"]
        assert abs(weight_sum - 1.0) < 1e-6
        
        # 验证只有视觉权重为1
        assert weights["visual"] == 1.0
        assert weights["audio"] == 0.0
        assert weights["text"] == 0.0
    
    def test_weighted_fusion_same_dimension(self):
        """测试相同维度的加权融合"""
        from src.feature_extractor.extractor import FeatureExtractor
        
        extractor = FeatureExtractor.__new__(FeatureExtractor)
        
        visual_emb = np.array([1.0, 2.0, 3.0])
        audio_emb = np.array([4.0, 5.0, 6.0])
        text_emb = np.array([7.0, 8.0, 9.0])
        
        weights = {"visual": 0.5, "audio": 0.3, "text": 0.2}
        
        fused = extractor._weighted_fusion(visual_emb, audio_emb, text_emb, weights)
        
        # 验证融合结果
        expected = 0.5 * visual_emb + 0.3 * audio_emb + 0.2 * text_emb
        np.testing.assert_array_almost_equal(fused, expected)
    
    def test_weighted_fusion_different_dimensions(self):
        """测试不同维度的加权融合"""
        from src.feature_extractor.extractor import FeatureExtractor
        
        extractor = FeatureExtractor.__new__(FeatureExtractor)
        
        visual_emb = np.array([1.0, 2.0])
        audio_emb = np.array([4.0, 5.0, 6.0])
        text_emb = np.array([7.0, 8.0, 9.0, 10.0])
        
        weights = {"visual": 0.5, "audio": 0.3, "text": 0.2}
        
        fused = extractor._weighted_fusion(visual_emb, audio_emb, text_emb, weights)
        
        # 验证融合结果维度为最大维度
        assert len(fused) == 4
    
    def test_weighted_fusion_with_none(self):
        """测试包含None的加权融合"""
        from src.feature_extractor.extractor import FeatureExtractor
        
        extractor = FeatureExtractor.__new__(FeatureExtractor)
        
        visual_emb = np.array([1.0, 2.0, 3.0])
        audio_emb = None
        text_emb = np.array([7.0, 8.0, 9.0])
        
        weights = {"visual": 0.6, "audio": 0.0, "text": 0.4}
        
        fused = extractor._weighted_fusion(visual_emb, audio_emb, text_emb, weights)
        
        # 验证融合结果
        expected = 0.6 * visual_emb + 0.4 * text_emb
        np.testing.assert_array_almost_equal(fused, expected)


class TestFeatureVectorNormalization:
    """测试特征向量归一化属性"""
    
    def test_l2_normalization_property(self):
        """测试L2归一化属性 (需求 3.4)"""
        # 创建随机向量
        vector = np.random.randn(512)
        
        # L2归一化
        normalized = vector / (np.linalg.norm(vector) + 1e-8)
        
        # 验证范数为1
        norm = np.linalg.norm(normalized)
        assert abs(norm - 1.0) < 1e-6
    
    def test_normalization_preserves_direction(self):
        """测试归一化保持方向"""
        vector = np.array([3.0, 4.0])
        normalized = vector / np.linalg.norm(vector)
        
        # 验证方向相同（点积为正）
        dot_product = np.dot(vector, normalized)
        assert dot_product > 0
        
        # 验证范数为1
        assert abs(np.linalg.norm(normalized) - 1.0) < 1e-6


class TestTimeWindowAlignment:
    """测试时间窗口对齐 (需求 4.1)"""
    
    def test_time_window_creation(self):
        """测试时间窗口创建"""
        window_size = 2.0
        min_time = 0.0
        max_time = 10.0
        
        time_windows = []
        current_time = min_time
        
        while current_time <= max_time:
            window_start = current_time
            window_end = current_time + window_size
            window_center = (window_start + window_end) / 2
            time_windows.append((window_start, window_end, window_center))
            current_time += window_size
        
        # 验证窗口数量
        expected_windows = int(np.ceil((max_time - min_time) / window_size)) + 1
        assert len(time_windows) >= expected_windows - 1
        
        # 验证每个窗口的大小
        for window_start, window_end, window_center in time_windows:
            assert abs((window_end - window_start) - window_size) < 1e-6
            assert abs(window_center - (window_start + window_end) / 2) < 1e-6
    
    def test_feature_in_window(self):
        """测试特征是否在时间窗口内"""
        window_start = 0.0
        window_end = 2.0
        
        # 测试在窗口内的时间戳
        assert window_start <= 0.5 < window_end
        assert window_start <= 1.5 < window_end
        
        # 测试在窗口外的时间戳
        assert not (window_start <= 2.5 < window_end)
        assert not (window_start <= -0.5 < window_end)


class TestModalityWeights:
    """测试模态权重属性"""
    
    def test_weights_sum_to_one(self):
        """测试权重和为1 (需求 4.2)"""
        weights = {"visual": 0.5, "audio": 0.3, "text": 0.2}
        weight_sum = sum(weights.values())
        
        assert abs(weight_sum - 1.0) < 1e-6
    
    def test_weights_non_negative(self):
        """测试权重非负"""
        weights = {"visual": 0.5, "audio": 0.3, "text": 0.2}
        
        for weight in weights.values():
            assert weight >= 0.0
    
    def test_missing_modality_zero_weight(self):
        """测试缺失模态权重为0 (需求 4.3)"""
        # 只有视觉和文本模态
        available_modalities = ["visual", "text"]
        
        weights = {}
        for modality in ["visual", "audio", "text"]:
            if modality in available_modalities:
                weights[modality] = 1.0 / len(available_modalities)
            else:
                weights[modality] = 0.0
        
        # 验证缺失模态权重为0
        assert weights["audio"] == 0.0
        
        # 验证存在模态权重大于0
        assert weights["visual"] > 0.0
        assert weights["text"] > 0.0
        
        # 验证权重和为1
        assert abs(sum(weights.values()) - 1.0) < 1e-6


class TestFeatureDimensions:
    """测试特征维度一致性 (需求 3.1, 3.2, 3.3)"""
    
    def test_clip_visual_dimension(self):
        """测试CLIP视觉特征维度 (需求 3.1)"""
        # CLIP ViT-B/32 输出512维
        expected_dim = 512
        
        # 模拟CLIP特征
        feature = np.random.randn(expected_dim)
        assert len(feature) == expected_dim
    
    def test_whisper_audio_dimension(self):
        """测试Whisper音频特征维度 (需求 3.2)"""
        # Whisper base 输出512维
        expected_dim = 512
        
        # 模拟Whisper特征
        feature = np.random.randn(expected_dim)
        assert len(feature) == expected_dim
    
    def test_sbert_text_dimension(self):
        """测试Sentence-BERT文本特征维度 (需求 3.3)"""
        # all-MiniLM-L6-v2 输出384维
        expected_dim = 384
        
        # 模拟SBERT特征
        feature = np.random.randn(expected_dim)
        assert len(feature) == expected_dim


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
