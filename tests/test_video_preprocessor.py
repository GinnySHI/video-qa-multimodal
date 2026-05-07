"""
测试视频预处理器 - Task 3.3
"""

import pytest
from pathlib import Path
from uuid import uuid4
from unittest.mock import Mock, patch, MagicMock

from src.video_preprocessor.preprocessor import VideoPreprocessor, VideoDecodingError
from src.database.models import VideoStatus
from src.database.crud import VideoCRUD


class TestVideoMetadataExtraction:
    """测试视频元数据提取功能"""
    
    def test_extract_metadata_success(self):
        """测试成功提取视频元数据"""
        preprocessor = VideoPreprocessor()
        
        # Mock ffmpeg.probe返回值
        mock_probe_data = {
            'format': {
                'duration': '10.5',
                'bit_rate': '5000000'
            },
            'streams': [
                {
                    'codec_type': 'video',
                    'codec_name': 'h264',
                    'width': 1920,
                    'height': 1080,
                    'r_frame_rate': '30/1'
                },
                {
                    'codec_type': 'audio',
                    'codec_name': 'aac'
                }
            ]
        }
        
        with patch('ffmpeg.probe', return_value=mock_probe_data):
            metadata = preprocessor.extract_metadata('test_video.mp4')
            
            assert metadata['duration'] == 10.5
            assert metadata['width'] == 1920
            assert metadata['height'] == 1080
            assert metadata['fps'] == 30.0
            assert metadata['codec'] == 'h264'
            assert metadata['bitrate'] == 5000000
            assert metadata['has_audio'] is True
    
    def test_extract_metadata_no_audio(self):
        """测试提取无音频视频的元数据"""
        preprocessor = VideoPreprocessor()
        
        mock_probe_data = {
            'format': {
                'duration': '5.0',
                'bit_rate': '3000000'
            },
            'streams': [
                {
                    'codec_type': 'video',
                    'codec_name': 'h264',
                    'width': 1280,
                    'height': 720,
                    'r_frame_rate': '24/1'
                }
            ]
        }
        
        with patch('ffmpeg.probe', return_value=mock_probe_data):
            metadata = preprocessor.extract_metadata('test_video.mp4')
            
            assert metadata['has_audio'] is False
    
    def test_extract_metadata_fractional_fps(self):
        """测试提取分数帧率"""
        preprocessor = VideoPreprocessor()
        
        mock_probe_data = {
            'format': {
                'duration': '10.0',
                'bit_rate': '4000000'
            },
            'streams': [
                {
                    'codec_type': 'video',
                    'codec_name': 'h264',
                    'width': 1920,
                    'height': 1080,
                    'r_frame_rate': '30000/1001'  # 29.97 fps
                }
            ]
        }
        
        with patch('ffmpeg.probe', return_value=mock_probe_data):
            metadata = preprocessor.extract_metadata('test_video.mp4')
            
            # 30000/1001 ≈ 29.97
            assert abs(metadata['fps'] - 29.97) < 0.01
    
    def test_extract_metadata_no_video_stream(self):
        """测试没有视频流的情况"""
        preprocessor = VideoPreprocessor()
        
        mock_probe_data = {
            'format': {
                'duration': '10.0',
                'bit_rate': '128000'
            },
            'streams': [
                {
                    'codec_type': 'audio',
                    'codec_name': 'aac'
                }
            ]
        }
        
        with patch('ffmpeg.probe', return_value=mock_probe_data):
            with pytest.raises(VideoDecodingError, match="未找到视频流"):
                preprocessor.extract_metadata('audio_only.mp4')
    
    def test_extract_metadata_ffmpeg_error(self):
        """测试FFmpeg解码错误"""
        preprocessor = VideoPreprocessor()
        
        # Mock ffmpeg.Error
        mock_error = MagicMock()
        mock_error.stderr = b"Invalid data found when processing input"
        
        with patch('ffmpeg.probe', side_effect=Exception("FFmpeg error")):
            with pytest.raises(VideoDecodingError):
                preprocessor.extract_metadata('corrupted_video.mp4')


class TestVideoDecoding:
    """测试视频解码功能"""
    
    def test_decode_video_success(self):
        """测试成功解码视频"""
        preprocessor = VideoPreprocessor()
        video_id = uuid4()
        
        # Mock数据库会话
        mock_db = Mock()
        
        # Mock VideoCRUD方法
        mock_video = Mock()
        mock_video.id = str(video_id)
        
        with patch.object(VideoCRUD, 'update_status', return_value=mock_video) as mock_update_status, \
             patch.object(VideoCRUD, 'update', return_value=mock_video) as mock_update, \
             patch.object(preprocessor, 'extract_metadata') as mock_extract:
            
            # 设置extract_metadata返回值
            mock_extract.return_value = {
                'duration': 10.5,
                'width': 1920,
                'height': 1080,
                'fps': 30.0,
                'codec': 'h264',
                'bitrate': 5000000,
                'has_audio': True
            }
            
            # 执行解码
            metadata = preprocessor.decode_video(video_id, 'test_video.mp4', mock_db)
            
            # 验证状态更新为PROCESSING
            mock_update_status.assert_called_once_with(
                db=mock_db,
                video_id=video_id,
                status=VideoStatus.PROCESSING
            )
            
            # 验证元数据更新
            mock_update.assert_called_once()
            update_call_args = mock_update.call_args
            assert update_call_args.kwargs['video_id'] == video_id
            assert update_call_args.kwargs['duration'] == 10.5
            assert update_call_args.kwargs['width'] == 1920
            assert update_call_args.kwargs['height'] == 1080
            
            # 验证返回的元数据
            assert metadata['duration'] == 10.5
            assert metadata['codec'] == 'h264'
    
    def test_decode_video_not_found(self):
        """测试视频不存在的情况"""
        preprocessor = VideoPreprocessor()
        video_id = uuid4()
        mock_db = Mock()
        
        with patch.object(VideoCRUD, 'update_status', return_value=None):
            with pytest.raises(VideoDecodingError, match="不存在"):
                preprocessor.decode_video(video_id, 'test_video.mp4', mock_db)
    
    def test_decode_video_extraction_failure(self):
        """测试元数据提取失败时更新状态为FAILED"""
        preprocessor = VideoPreprocessor()
        video_id = uuid4()
        mock_db = Mock()
        
        mock_video = Mock()
        mock_video.id = str(video_id)
        
        with patch.object(VideoCRUD, 'update_status', return_value=mock_video) as mock_update_status, \
             patch.object(preprocessor, 'extract_metadata', side_effect=VideoDecodingError("解码失败")):
            
            with pytest.raises(VideoDecodingError):
                preprocessor.decode_video(video_id, 'corrupted_video.mp4', mock_db)
            
            # 验证状态更新为FAILED
            calls = mock_update_status.call_args_list
            assert len(calls) == 2
            
            # 第一次调用：设置为PROCESSING
            assert calls[0].kwargs['status'] == VideoStatus.PROCESSING
            
            # 第二次调用：设置为FAILED
            assert calls[1].kwargs['status'] == VideoStatus.FAILED
            assert calls[1].kwargs['error_message'] is not None
            assert "解码失败" in calls[1].kwargs['error_message']
    
    def test_decode_video_unexpected_error(self):
        """测试未预期错误时更新状态为FAILED"""
        preprocessor = VideoPreprocessor()
        video_id = uuid4()
        mock_db = Mock()
        
        mock_video = Mock()
        mock_video.id = str(video_id)
        
        with patch.object(VideoCRUD, 'update_status', return_value=mock_video) as mock_update_status, \
             patch.object(preprocessor, 'extract_metadata', side_effect=RuntimeError("未知错误")):
            
            with pytest.raises(VideoDecodingError):
                preprocessor.decode_video(video_id, 'test_video.mp4', mock_db)
            
            # 验证状态更新为FAILED
            calls = mock_update_status.call_args_list
            assert len(calls) == 2
            assert calls[1].kwargs['status'] == VideoStatus.FAILED
            assert "未知错误" in calls[1].kwargs['error_message']


class TestErrorHandling:
    """测试错误处理场景"""
    
    def test_video_decoding_error_message(self):
        """测试VideoDecodingError异常消息"""
        error = VideoDecodingError("测试错误消息")
        assert str(error) == "测试错误消息"
    
    def test_missing_metadata_fields(self):
        """测试缺少元数据字段的情况"""
        preprocessor = VideoPreprocessor()
        
        # 缺少某些字段的probe数据
        mock_probe_data = {
            'format': {
                'duration': '10.0'
                # 缺少bit_rate
            },
            'streams': [
                {
                    'codec_type': 'video',
                    'codec_name': 'h264',
                    'width': 1920,
                    'height': 1080,
                    'r_frame_rate': '30/1'
                }
            ]
        }
        
        with patch('ffmpeg.probe', return_value=mock_probe_data):
            metadata = preprocessor.extract_metadata('test_video.mp4')
            
            # 应该使用默认值
            assert metadata['bitrate'] == 0
            assert metadata['has_audio'] is False
