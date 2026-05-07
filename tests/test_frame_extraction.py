"""
测试视频帧提取功能 - Task 3.4
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
import numpy as np

from src.video_preprocessor.preprocessor import VideoPreprocessor, VideoDecodingError
from src.models.preprocessing import Frame


class TestAdaptiveFPSCalculation:
    def test_short_video_fps(self):
        preprocessor = VideoPreprocessor()
        assert preprocessor.calculate_adaptive_fps(10.0) == 1.0
    
    def test_medium_video_fps(self):
        preprocessor = VideoPreprocessor()
        assert preprocessor.calculate_adaptive_fps(30.0) == 0.5


class TestFrameExtraction:
    def test_extract_frames_success(self):
        preprocessor = VideoPreprocessor()
        
        mock_cap = MagicMock()
        mock_cap.isOpened.return_value = True
        mock_cap.get.return_value = 30.0
        
        mock_frame = np.zeros((480, 640, 3), dtype=np.uint8)
        mock_cap.read.return_value = (True, mock_frame)
        
        mock_buffer = np.array([1, 2, 3, 4, 5], dtype=np.uint8)
        
        with patch('cv2.VideoCapture', return_value=mock_cap), patch('cv2.imencode', return_value=(True, mock_buffer)):
            frames = preprocessor.extract_frames('test_video.mp4', duration=5.0, max_frames=10)
            
            assert len(frames) > 0
            assert all(isinstance(frame, Frame) for frame in frames)
            
            for i in range(1, len(frames)):
                assert frames[i].timestamp > frames[i-1].timestamp
            
            assert frames[0].timestamp == 0.0
            assert mock_cap.release.called
