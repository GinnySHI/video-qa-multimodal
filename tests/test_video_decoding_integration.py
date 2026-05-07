"""
集成测试 - 视频解码和元数据提取 (Task 3.3)

此测试演示完整的视频解码工作流程
"""

import pytest
from pathlib import Path
from uuid import uuid4
from unittest.mock import Mock, patch

from src.video_preprocessor.preprocessor import VideoPreprocessor, VideoDecodingError
from src.database.models import VideoStatus
from src.database.crud import VideoCRUD


class TestVideoDecodingIntegration:
    """集成测试：视频解码和元数据提取"""
    
    def test_complete_video_decoding_workflow(self):
        """
        测试完整的视频解码工作流程
        
        工作流程：
        1. 视频状态更新为PROCESSING
        2. 使用FFmpeg提取元数据
        3. 更新数据库中的视频信息
        4. 验证所有数据正确存储
        """
        preprocessor = VideoPreprocessor()
        video_id = uuid4()
        video_path = "test_video.mp4"
        
        # Mock数据库会话
        mock_db = Mock()
        
        # Mock视频对象
        mock_video = Mock()
        mock_video.id = str(video_id)
        mock_video.status = VideoStatus.PROCESSING
        
        # Mock FFmpeg probe数据
        mock_probe_data = {
            'format': {
                'duration': '120.5',  # 2分钟视频
                'bit_rate': '8000000'  # 8 Mbps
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
                    'codec_name': 'aac',
                    'sample_rate': '48000'
                }
            ]
        }
        
        with patch.object(VideoCRUD, 'update_status', return_value=mock_video) as mock_update_status, \
             patch.object(VideoCRUD, 'update', return_value=mock_video) as mock_update, \
             patch('ffmpeg.probe', return_value=mock_probe_data):
            
            # 执行视频解码
            metadata = preprocessor.decode_video(video_id, video_path, mock_db)
            
            # 验证步骤 1: 状态更新为PROCESSING
            assert mock_update_status.call_count >= 1
            first_call = mock_update_status.call_args_list[0]
            assert first_call.kwargs['video_id'] == video_id
            assert first_call.kwargs['status'] == VideoStatus.PROCESSING
            
            # 验证步骤 2: 元数据提取成功
            assert metadata['duration'] == 120.5
            assert metadata['width'] == 1920
            assert metadata['height'] == 1080
            assert metadata['fps'] == 30.0
            assert metadata['codec'] == 'h264'
            assert metadata['bitrate'] == 8000000
            assert metadata['has_audio'] is True
            
            # 验证步骤 3: 数据库更新
            assert mock_update.called
            update_kwargs = mock_update.call_args.kwargs
            assert update_kwargs['video_id'] == video_id
            assert update_kwargs['duration'] == 120.5
            assert update_kwargs['width'] == 1920
            assert update_kwargs['height'] == 1080
            assert update_kwargs['format'] == 'h264'
            
            # 验证video_metadata字段
            video_metadata = update_kwargs['video_metadata']
            assert video_metadata['fps'] == 30.0
            assert video_metadata['codec'] == 'h264'
            assert video_metadata['bitrate'] == 8000000
            assert video_metadata['hasAudio'] is True
            assert video_metadata['hasSubtitles'] is False
    
    def test_video_decoding_failure_workflow(self):
        """
        测试视频解码失败的工作流程
        
        验证需求 14.1: IF 视频解码失败 THEN THE System SHALL 
        将视频状态设置为"FAILED"并记录详细错误信息
        """
        preprocessor = VideoPreprocessor()
        video_id = uuid4()
        video_path = "corrupted_video.mp4"
        
        mock_db = Mock()
        mock_video = Mock()
        mock_video.id = str(video_id)
        
        # Mock FFmpeg错误
        mock_error = Exception("Invalid data found")
        
        with patch.object(VideoCRUD, 'update_status', return_value=mock_video) as mock_update_status, \
             patch('ffmpeg.probe', side_effect=mock_error):
            
            # 执行解码，应该抛出异常
            with pytest.raises(VideoDecodingError):
                preprocessor.decode_video(video_id, video_path, mock_db)
            
            # 验证状态更新调用
            assert mock_update_status.call_count == 2
            
            # 第一次调用：设置为PROCESSING
            first_call = mock_update_status.call_args_list[0]
            assert first_call.kwargs['status'] == VideoStatus.PROCESSING
            
            # 第二次调用：设置为FAILED并记录错误
            second_call = mock_update_status.call_args_list[1]
            assert second_call.kwargs['status'] == VideoStatus.FAILED
            assert second_call.kwargs['error_message'] is not None
            assert len(second_call.kwargs['error_message']) > 0
    
    def test_various_video_formats(self):
        """测试不同视频格式的元数据提取"""
        preprocessor = VideoPreprocessor()
        
        test_cases = [
            {
                'codec': 'h264',
                'width': 1920,
                'height': 1080,
                'fps': '30/1',
                'expected_fps': 30.0
            },
            {
                'codec': 'vp9',
                'width': 3840,
                'height': 2160,
                'fps': '60/1',
                'expected_fps': 60.0
            },
            {
                'codec': 'hevc',
                'width': 1280,
                'height': 720,
                'fps': '24000/1001',  # 23.976 fps
                'expected_fps': 23.976
            }
        ]
        
        for test_case in test_cases:
            mock_probe_data = {
                'format': {
                    'duration': '10.0',
                    'bit_rate': '5000000'
                },
                'streams': [
                    {
                        'codec_type': 'video',
                        'codec_name': test_case['codec'],
                        'width': test_case['width'],
                        'height': test_case['height'],
                        'r_frame_rate': test_case['fps']
                    }
                ]
            }
            
            with patch('ffmpeg.probe', return_value=mock_probe_data):
                metadata = preprocessor.extract_metadata('test_video.mp4')
                
                assert metadata['codec'] == test_case['codec']
                assert metadata['width'] == test_case['width']
                assert metadata['height'] == test_case['height']
                assert abs(metadata['fps'] - test_case['expected_fps']) < 0.01


class TestRequirementValidation:
    """验证需求满足情况"""
    
    def test_requirement_2_1_status_update(self):
        """
        验证需求 2.1: WHEN 视频处理开始 THEN THE Video_Preprocessor 
        SHALL 将视频状态更新为"PROCESSING"
        """
        preprocessor = VideoPreprocessor()
        video_id = uuid4()
        mock_db = Mock()
        mock_video = Mock()
        
        mock_probe_data = {
            'format': {'duration': '10.0', 'bit_rate': '5000000'},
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
        
        with patch.object(VideoCRUD, 'update_status', return_value=mock_video) as mock_update_status, \
             patch.object(VideoCRUD, 'update'), \
             patch('ffmpeg.probe', return_value=mock_probe_data):
            
            preprocessor.decode_video(video_id, 'test.mp4', mock_db)
            
            # 验证第一次调用更新状态为PROCESSING
            first_call = mock_update_status.call_args_list[0]
            assert first_call.kwargs['status'] == VideoStatus.PROCESSING
    
    def test_requirement_2_2_metadata_extraction(self):
        """
        验证需求 2.2: WHEN 处理视频文件 THEN THE Video_Preprocessor 
        SHALL 提取视频元数据（时长、分辨率、帧率、编码格式）
        """
        preprocessor = VideoPreprocessor()
        
        mock_probe_data = {
            'format': {
                'duration': '125.75',
                'bit_rate': '10000000'
            },
            'streams': [
                {
                    'codec_type': 'video',
                    'codec_name': 'h265',
                    'width': 3840,
                    'height': 2160,
                    'r_frame_rate': '60/1'
                }
            ]
        }
        
        with patch('ffmpeg.probe', return_value=mock_probe_data):
            metadata = preprocessor.extract_metadata('test.mp4')
            
            # 验证所有必需的元数据字段
            assert 'duration' in metadata
            assert 'width' in metadata
            assert 'height' in metadata
            assert 'fps' in metadata
            assert 'codec' in metadata
            
            # 验证值的正确性
            assert metadata['duration'] == 125.75
            assert metadata['width'] == 3840
            assert metadata['height'] == 2160
            assert metadata['fps'] == 60.0
            assert metadata['codec'] == 'h265'
    
    def test_requirement_14_1_failure_handling(self):
        """
        验证需求 14.1: IF 视频解码失败 THEN THE System SHALL 
        将视频状态设置为"FAILED"并记录详细错误信息
        """
        preprocessor = VideoPreprocessor()
        video_id = uuid4()
        mock_db = Mock()
        mock_video = Mock()
        
        with patch.object(VideoCRUD, 'update_status', return_value=mock_video) as mock_update_status, \
             patch('ffmpeg.probe', side_effect=Exception("Decoding error")):
            
            with pytest.raises(VideoDecodingError):
                preprocessor.decode_video(video_id, 'bad.mp4', mock_db)
            
            # 验证状态设置为FAILED
            failed_call = mock_update_status.call_args_list[-1]
            assert failed_call.kwargs['status'] == VideoStatus.FAILED
            
            # 验证记录了详细错误信息
            assert failed_call.kwargs['error_message'] is not None
            error_msg = failed_call.kwargs['error_message']
            assert len(error_msg) > 0
            assert 'error' in error_msg.lower() or '错误' in error_msg
