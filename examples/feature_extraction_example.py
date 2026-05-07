"""
多模态特征提取示例

演示如何使用FeatureExtractor提取视觉、音频和文本特征，并进行融合
"""

import numpy as np
from uuid import uuid4

from src.feature_extractor.extractor import FeatureExtractor
from src.models.preprocessing import AudioData, AudioSegment, Frame, Subtitle


def create_sample_data():
    """创建示例数据"""
    video_id = uuid4()
    
    # 创建示例视频帧
    frames = []
    for i in range(5):
        image_array = np.random.randint(0, 255, (224, 224, 3), dtype=np.uint8)
        frame = Frame(
            timestamp=float(i),
            image_data=image_array,
            frame_index=i
        )
        frames.append(frame)
    
    # 创建示例音频数据
    sample_rate = 16000
    audio_array = np.random.randn(sample_rate).astype(np.float32).tolist()
    audio_segment = AudioSegment(
        start_time=0.0,
        end_time=1.0,
        audio_data=b"dummy_audio_data",
        audio_array=audio_array
    )
    audio_data = AudioData(
        sample_rate=sample_rate,
        audio_segments=[audio_segment]
    )
    
    # 创建示例字幕
    subtitles = [
        Subtitle(start_time=0.0, end_time=2.0, text="这是第一段字幕"),
        Subtitle(start_time=2.0, end_time=4.0, text="这是第二段字幕"),
        Subtitle(start_time=4.0, end_time=6.0, text="这是第三段字幕"),
    ]
    
    return video_id, frames, audio_data, subtitles


def main():
    """主函数"""
    print("=" * 60)
    print("多模态特征提取示例")
    print("=" * 60)
    
    # 创建示例数据
    print("\n1. 创建示例数据...")
    video_id, frames, audio_data, subtitles = create_sample_data()
    print(f"   视频ID: {video_id}")
    print(f"   帧数: {len(frames)}")
    print(f"   音频片段数: {len(audio_data.audio_segments)}")
    print(f"   字幕数: {len(subtitles)}")
    
    # 初始化特征提取器
    print("\n2. 初始化特征提取器...")
    print("   注意: 首次运行会下载预训练模型，可能需要几分钟")
    try:
        extractor = FeatureExtractor()
        print("   ✓ 特征提取器初始化成功")
    except Exception as e:
        print(f"   ✗ 初始化失败: {e}")
        return
    
    # 提取视觉特征
    print("\n3. 提取视觉特征...")
    try:
        visual_features = extractor.extract_visual_features(frames, video_id)
        print(f"   ✓ 提取了 {len(visual_features)} 个视觉特征")
        print(f"   特征维度: {len(visual_features[0].embedding)}")
        
        # 验证L2归一化
        norm = np.linalg.norm(visual_features[0].embedding)
        print(f"   L2范数: {norm:.6f} (应该接近1.0)")
    except Exception as e:
        print(f"   ✗ 提取失败: {e}")
        visual_features = []
    
    # 提取音频特征
    print("\n4. 提取音频特征...")
    try:
        audio_features, transcript = extractor.extract_audio_features(audio_data, video_id)
        print(f"   ✓ 提取了 {len(audio_features)} 个音频特征")
        print(f"   特征维度: {len(audio_features[0].embedding)}")
        print(f"   转录文本: {transcript[:50]}..." if len(transcript) > 50 else f"   转录文本: {transcript}")
        
        # 验证L2归一化
        norm = np.linalg.norm(audio_features[0].embedding)
        print(f"   L2范数: {norm:.6f} (应该接近1.0)")
    except Exception as e:
        print(f"   ✗ 提取失败: {e}")
        audio_features = []
    
    # 提取文本特征
    print("\n5. 提取文本特征...")
    try:
        text_features = extractor.extract_text_features(subtitles, video_id)
        print(f"   ✓ 提取了 {len(text_features)} 个文本特征")
        print(f"   特征维度: {len(text_features[0].embedding)}")
        
        # 验证L2归一化
        norm = np.linalg.norm(text_features[0].embedding)
        print(f"   L2范数: {norm:.6f} (应该接近1.0)")
    except Exception as e:
        print(f"   ✗ 提取失败: {e}")
        text_features = []
    
    # 融合多模态特征
    print("\n6. 融合多模态特征...")
    try:
        fused_features = extractor.fuse_features(
            visual_features, audio_features, text_features, video_id, window_size=2.0
        )
        print(f"   ✓ 生成了 {len(fused_features)} 个融合特征")
        print(f"   特征维度: {len(fused_features[0].embedding)}")
        
        # 验证L2归一化
        norm = np.linalg.norm(fused_features[0].embedding)
        print(f"   L2范数: {norm:.6f} (应该接近1.0)")
        
        # 显示权重信息
        feature = fused_features[0]
        visual_weight = float(feature.metadata["visual_weight"])
        audio_weight = float(feature.metadata["audio_weight"])
        text_weight = float(feature.metadata["text_weight"])
        weight_sum = visual_weight + audio_weight + text_weight
        
        print(f"\n   模态权重:")
        print(f"   - 视觉: {visual_weight:.4f}")
        print(f"   - 音频: {audio_weight:.4f}")
        print(f"   - 文本: {text_weight:.4f}")
        print(f"   - 总和: {weight_sum:.6f} (应该等于1.0)")
    except Exception as e:
        print(f"   ✗ 融合失败: {e}")
    
    print("\n" + "=" * 60)
    print("示例完成!")
    print("=" * 60)


if __name__ == "__main__":
    main()
