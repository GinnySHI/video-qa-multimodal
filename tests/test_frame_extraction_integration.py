"""
集成测试：验证帧提取功能与实际视频文件
"""

import pytest
from pathlib import Path
from src.video_preprocessor.preprocessor import VideoPreprocessor


class TestFrameExtractionIntegration:
    def test_extract_frames_with_test_video(self):
        """使用实际测试视频验证帧提取"""
        # 检查测试视频是否存在
        test_video_path = Path('data/test_videos/test_video.mp4')
        
        if not test_video_path.exists():
            pytest.skip('测试视频不存在，跳过集成测试')
        
        preprocessor = VideoPreprocessor()
        
        # 提取元数据
        metadata = preprocessor.extract_metadata(str(test_video_path))
        
        # 提取帧
        frames = preprocessor.extract_frames(
            str(test_video_path),
            duration=metadata['duration'],
            max_frames=100
        )
        
        # 验证帧提取结果
        assert len(frames) > 0
        assert frames[0].timestamp == 0.0
        
        # 验证时间戳严格递增
        for i in range(1, len(frames)):
            assert frames[i].timestamp > frames[i-1].timestamp
        
        # 验证帧数据不为空
        for frame in frames:
            assert len(frame.image_data) > 0
            assert frame.frame_index >= 0
