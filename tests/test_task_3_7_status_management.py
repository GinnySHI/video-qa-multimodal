"""
测试任务 3.7: 视频处理状态管理
测试 process_video_complete 方法的完整工作流程和状态转换
"""

import pytest
from pathlib import Path
from uuid import uuid4
from unittest.mock import Mock, patch, MagicMock

from src.video_preprocessor.preprocessor import VideoPreprocessor, VideoDecodingError
from src.database.models import VideoStatus
from src.database.crud import VideoCRUD
from src.models.preprocessing import Frame, AudioData, AudioSegment, Subtitle


class TestProcessVideoComplete:
    """测试完整视频处理工作流程"""
    
    @pytest.fixture
    def preprocessor(self):
        """创建预处理器实例"""
        return VideoPreprocessor()
    
    @pytest.fixture
    def mock_db(self):
        """创建模拟数据库会话"""
        return Mock()
    
    @pytest.fixture
    def video_id(self):
        """创建测试视频ID"""
        return uuid4()
    
    @pytest.fixture
    def mock_metadata(self):
        """创建模拟元数据"""
        return {
            'duration': 10.0,
            'width': 1920,
            'height': 1080,
            'fps': 30.0,
            'codec': 'h264',
            'bitrate': 5000000,
            'has_audio': True
        }
    
    @pytest.fixture
    def mock_frames(self):
        """创建模拟帧列表"""
        return [
            Frame(timestamp=0.0, image_data=b'frame0', frame_index=0),
            Frame(timestamp=1.0, image_data=b'frame1', frame_index=1),
            Frame(timestamp=2.0, image_data=b'frame2', frame_index=2),
        ]
    
    @pytest.fixture
    def mock_audio(self):
        """创建模拟音频数据"""
        return AudioData(
            sample_rate=44100,
            audio_segments=[
                AudioSegment(start_time=0.0, end_time=2.0, audio_data=b'audio0'),
                AudioSegment(start_time=2.0, end_time=4.0, audio_data=b'audio1'),
            ]
        )
    
    @pytest.fixture
    def mock_subtitles(self):
        """创建模拟字幕列表"""
        return [
            Subtitle(start_time=0.0, end_time=2.0, text="第一条字幕"),
            Subtitle(start_time=2.0, end_time=4.0, text="第二条字幕"),
        ]
    
    def test_process_video_complete_success_with_all_data(
        self, preprocessor, mock_db, video_id, mock_metadata, 
        mock_frames, mock_audio, mock_subtitles
    ):
        """测试成功处理包含所有数据（视频、音频、字幕）的视频"""
        
        # Mock所有方法
        with patch.object(preprocessor, 'decode_video', return_value=mock_metadata) as mock_decode, \
             patch.object(preprocessor, 'extract_frames', return_value=mock_frames) as mock_extract_frames, \
             patch.object(preprocessor, 'extract_audio', return_value=mock_audio) as mock_extract_audio, \
             patch.object(preprocessor, 'extract_subtitles', return_value=mock_subtitles) as mock_extract_subs, \
             patch.object(VideoCRUD, 'update_status') as mock_update_status, \
             patch.object(VideoCRUD, 'update') as mock_update:
            
            # 执行完整处理
            result = preprocessor.process_video_complete(
                video_id=video_id,
                video_path='/path/to/video.mp4',
                db=mock_db
            )
            
            # 验证所有步骤都被调用
            mock_decode.assert_called_once_with(
                video_id=video_id,
                video_path='/path/to/video.mp4',
                db=mock_db
            )
            mock_extract_frames.assert_called_once_with(
                video_path='/path/to/video.mp4',
                duration=10.0
            )
            mock_extract_audio.assert_called_once_with(
                video_path='/path/to/video.mp4',
                duration=10.0
            )
            mock_extract_subs.assert_called_once_with(
                video_path='/path/to/video.mp4',
                subtitle_path=None
            )
            
            # 验证字幕元数据更新
            mock_update.assert_called_once()
            update_call_kwargs = mock_update.call_args[1]
            assert update_call_kwargs['video_id'] == video_id
            assert update_call_kwargs['video_metadata']['hasSubtitles'] is True
            
            # 验证状态更新为READY
            mock_update_status.assert_called_once_with(
                db=mock_db,
                video_id=video_id,
                status=VideoStatus.READY
            )
            
            # 验证返回结果
            assert result['video_id'] == str(video_id)
            assert result['metadata'] == mock_metadata
            assert result['frames'] == mock_frames
            assert result['audio'] == mock_audio
            assert result['subtitles'] == mock_subtitles
            assert result['status'] == VideoStatus.READY.value
    
    def test_process_video_complete_success_no_audio(
        self, preprocessor, mock_db, video_id, mock_frames, mock_subtitles
    ):
        """测试成功处理无音频的视频"""
        
        # 无音频的元数据
        metadata_no_audio = {
            'duration': 5.0,
            'width': 1280,
            'height': 720,
            'fps': 24.0,
            'codec': 'h264',
            'bitrate': 3000000,
            'has_audio': False
        }
        
        with patch.object(preprocessor, 'decode_video', return_value=metadata_no_audio), \
             patch.object(preprocessor, 'extract_frames', return_value=mock_frames), \
             patch.object(preprocessor, 'extract_audio') as mock_extract_audio, \
             patch.object(preprocessor, 'extract_subtitles', return_value=mock_subtitles), \
             patch.object(VideoCRUD, 'update_status'), \
             patch.object(VideoCRUD, 'update'):
            
            result = preprocessor.process_video_complete(
                video_id=video_id,
                video_path='/path/to/video.mp4',
                db=mock_db
            )
            
            # 验证音频提取未被调用（因为has_audio=False）
            mock_extract_audio.assert_not_called()
            
            # 验证返回结果中audio为None
            assert result['audio'] is None
            assert result['status'] == VideoStatus.READY.value
    
    def test_process_video_complete_success_no_subtitles(
        self, preprocessor, mock_db, video_id, mock_metadata, 
        mock_frames, mock_audio
    ):
        """测试成功处理无字幕的视频"""
        
        with patch.object(preprocessor, 'decode_video', return_value=mock_metadata), \
             patch.object(preprocessor, 'extract_frames', return_value=mock_frames), \
             patch.object(preprocessor, 'extract_audio', return_value=mock_audio), \
             patch.object(preprocessor, 'extract_subtitles', return_value=[]), \
             patch.object(VideoCRUD, 'update_status'), \
             patch.object(VideoCRUD, 'update') as mock_update:
            
            result = preprocessor.process_video_complete(
                video_id=video_id,
                video_path='/path/to/video.mp4',
                db=mock_db
            )
            
            # 验证字幕元数据未更新（因为没有字幕）
            mock_update.assert_not_called()
            
            # 验证返回结果中subtitles为空列表
            assert result['subtitles'] == []
            assert result['status'] == VideoStatus.READY.value
    
    def test_process_video_complete_decode_failure(
        self, preprocessor, mock_db, video_id
    ):
        """测试视频解码失败时的状态管理"""
        
        # Mock decode_video抛出异常
        with patch.object(
            preprocessor, 
            'decode_video', 
            side_effect=VideoDecodingError("解码失败")
        ) as mock_decode, \
             patch.object(VideoCRUD, 'update_status') as mock_update_status:
            
            # 执行应该抛出异常
            with pytest.raises(VideoDecodingError) as exc_info:
                preprocessor.process_video_complete(
                    video_id=video_id,
                    video_path='/path/to/video.mp4',
                    db=mock_db
                )
            
            # 验证异常被抛出（原始的VideoDecodingError）
            assert "解码失败" in str(exc_info.value)
            
            # 验证状态更新为FAILED（在decode_video内部已经更新）
            # process_video_complete会再次尝试更新状态
            assert mock_update_status.call_count >= 1
            
            # 检查最后一次调用是否设置为FAILED
            last_call = mock_update_status.call_args_list[-1]
            assert last_call[1]['status'] == VideoStatus.FAILED
            assert last_call[1]['error_message'] is not None
    
    def test_process_video_complete_frame_extraction_failure(
        self, preprocessor, mock_db, video_id, mock_metadata
    ):
        """测试帧提取失败时的状态管理"""
        
        with patch.object(preprocessor, 'decode_video', return_value=mock_metadata), \
             patch.object(
                 preprocessor, 
                 'extract_frames', 
                 side_effect=VideoDecodingError("帧提取失败")
             ), \
             patch.object(VideoCRUD, 'update_status') as mock_update_status:
            
            with pytest.raises(VideoDecodingError) as exc_info:
                preprocessor.process_video_complete(
                    video_id=video_id,
                    video_path='/path/to/video.mp4',
                    db=mock_db
                )
            
            # 验证状态更新为FAILED
            assert any(
                call[1]['status'] == VideoStatus.FAILED 
                for call in mock_update_status.call_args_list
            )
            
            # 验证错误消息包含失败信息
            failed_calls = [
                call for call in mock_update_status.call_args_list 
                if call[1]['status'] == VideoStatus.FAILED
            ]
            assert len(failed_calls) > 0
            assert failed_calls[0][1]['error_message'] is not None
    
    def test_process_video_complete_audio_extraction_failure(
        self, preprocessor, mock_db, video_id, mock_metadata, mock_frames
    ):
        """测试音频提取失败时的状态管理"""
        
        with patch.object(preprocessor, 'decode_video', return_value=mock_metadata), \
             patch.object(preprocessor, 'extract_frames', return_value=mock_frames), \
             patch.object(
                 preprocessor, 
                 'extract_audio', 
                 side_effect=VideoDecodingError("音频提取失败")
             ), \
             patch.object(VideoCRUD, 'update_status') as mock_update_status:
            
            with pytest.raises(VideoDecodingError):
                preprocessor.process_video_complete(
                    video_id=video_id,
                    video_path='/path/to/video.mp4',
                    db=mock_db
                )
            
            # 验证状态更新为FAILED
            assert any(
                call[1]['status'] == VideoStatus.FAILED 
                for call in mock_update_status.call_args_list
            )
    
    def test_process_video_complete_subtitle_extraction_failure(
        self, preprocessor, mock_db, video_id, mock_metadata, 
        mock_frames, mock_audio
    ):
        """测试字幕提取失败时的状态管理"""
        
        with patch.object(preprocessor, 'decode_video', return_value=mock_metadata), \
             patch.object(preprocessor, 'extract_frames', return_value=mock_frames), \
             patch.object(preprocessor, 'extract_audio', return_value=mock_audio), \
             patch.object(
                 preprocessor, 
                 'extract_subtitles', 
                 side_effect=VideoDecodingError("字幕提取失败")
             ), \
             patch.object(VideoCRUD, 'update_status') as mock_update_status:
            
            with pytest.raises(VideoDecodingError):
                preprocessor.process_video_complete(
                    video_id=video_id,
                    video_path='/path/to/video.mp4',
                    db=mock_db
                )
            
            # 验证状态更新为FAILED
            assert any(
                call[1]['status'] == VideoStatus.FAILED 
                for call in mock_update_status.call_args_list
            )
    
    def test_process_video_complete_unexpected_error(
        self, preprocessor, mock_db, video_id, mock_metadata, mock_frames
    ):
        """测试未预期错误时的状态管理"""
        
        with patch.object(preprocessor, 'decode_video', return_value=mock_metadata), \
             patch.object(preprocessor, 'extract_frames', return_value=mock_frames), \
             patch.object(
                 preprocessor, 
                 'extract_audio', 
                 side_effect=RuntimeError("未预期的错误")
             ), \
             patch.object(VideoCRUD, 'update_status') as mock_update_status:
            
            # 未预期的错误应该被转换为VideoDecodingError
            with pytest.raises(VideoDecodingError) as exc_info:
                preprocessor.process_video_complete(
                    video_id=video_id,
                    video_path='/path/to/video.mp4',
                    db=mock_db
                )
            
            # 验证错误消息包含"未知错误"
            assert "未知错误" in str(exc_info.value)
            
            # 验证状态更新为FAILED
            assert any(
                call[1]['status'] == VideoStatus.FAILED 
                for call in mock_update_status.call_args_list
            )
    
    def test_process_video_complete_with_external_subtitle(
        self, preprocessor, mock_db, video_id, mock_metadata, 
        mock_frames, mock_audio, mock_subtitles
    ):
        """测试使用外部字幕文件的处理"""
        
        with patch.object(preprocessor, 'decode_video', return_value=mock_metadata), \
             patch.object(preprocessor, 'extract_frames', return_value=mock_frames), \
             patch.object(preprocessor, 'extract_audio', return_value=mock_audio), \
             patch.object(preprocessor, 'extract_subtitles', return_value=mock_subtitles) as mock_extract_subs, \
             patch.object(VideoCRUD, 'update_status'), \
             patch.object(VideoCRUD, 'update'):
            
            result = preprocessor.process_video_complete(
                video_id=video_id,
                video_path='/path/to/video.mp4',
                db=mock_db,
                subtitle_path='/path/to/subtitle.srt'
            )
            
            # 验证字幕提取使用了外部字幕路径
            mock_extract_subs.assert_called_once_with(
                video_path='/path/to/video.mp4',
                subtitle_path='/path/to/subtitle.srt'
            )
            
            assert result['status'] == VideoStatus.READY.value


class TestStatusTransitionLogging:
    """测试状态转换日志记录"""
    
    @pytest.fixture
    def preprocessor(self):
        return VideoPreprocessor()
    
    def test_status_transitions_are_logged(
        self, preprocessor, caplog
    ):
        """测试所有状态转换都被记录到日志"""
        
        video_id = uuid4()
        mock_db = Mock()
        
        mock_metadata = {
            'duration': 5.0,
            'width': 1280,
            'height': 720,
            'fps': 24.0,
            'codec': 'h264',
            'bitrate': 3000000,
            'has_audio': False
        }
        
        mock_frames = [Frame(timestamp=0.0, image_data=b'frame0', frame_index=0)]
        
        with patch.object(preprocessor, 'decode_video', return_value=mock_metadata), \
             patch.object(preprocessor, 'extract_frames', return_value=mock_frames), \
             patch.object(preprocessor, 'extract_subtitles', return_value=[]), \
             patch.object(VideoCRUD, 'update_status'), \
             patch.object(VideoCRUD, 'update'):
            
            import logging
            caplog.set_level(logging.INFO)
            
            preprocessor.process_video_complete(
                video_id=video_id,
                video_path='/path/to/video.mp4',
                db=mock_db
            )
            
            # 验证日志包含状态转换信息
            log_messages = [record.message for record in caplog.records]
            
            # 检查关键日志消息
            assert any('状态转换: -> PROCESSING' in msg for msg in log_messages)
            assert any('状态转换: PROCESSING -> READY' in msg for msg in log_messages)
            assert any('完整视频处理流程成功完成' in msg for msg in log_messages)
    
    def test_failure_status_transitions_are_logged(
        self, preprocessor, caplog
    ):
        """测试失败时的状态转换日志"""
        
        video_id = uuid4()
        mock_db = Mock()
        
        with patch.object(
            preprocessor, 
            'decode_video', 
            side_effect=VideoDecodingError("解码失败")
        ), \
             patch.object(VideoCRUD, 'update_status'):
            
            import logging
            caplog.set_level(logging.INFO)
            
            with pytest.raises(VideoDecodingError):
                preprocessor.process_video_complete(
                    video_id=video_id,
                    video_path='/path/to/video.mp4',
                    db=mock_db
                )
            
            log_messages = [record.message for record in caplog.records]
            
            # 验证失败状态转换被记录
            assert any('状态转换: PROCESSING -> FAILED' in msg for msg in log_messages)
            assert any('视频处理失败' in msg for msg in log_messages)
