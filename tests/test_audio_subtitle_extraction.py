"""
测试音频和字幕提取功能 - Task 3.6
"""

import pytest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock, mock_open
import tempfile

from src.video_preprocessor.preprocessor import VideoPreprocessor, VideoDecodingError
from src.models.preprocessing import AudioData, AudioSegment, Subtitle


class TestAudioExtraction:
    """测试音频提取功能"""
    
    def test_extract_audio_with_audio_track(self):
        """测试提取包含音频轨道的视频"""
        preprocessor = VideoPreprocessor()
        
        # Mock ffmpeg.probe返回值
        mock_probe_data = {
            'streams': [
                {
                    'codec_type': 'video',
                    'codec_name': 'h264'
                },
                {
                    'codec_type': 'audio',
                    'codec_name': 'aac',
                    'sample_rate': '44100'
                }
            ]
        }
        
        # Mock音频数据（WAV格式：44字节头 + 音频数据）
        # 模拟10秒的音频数据
        sample_rate = 16000  # FFmpeg output is normalized for Whisper
        duration = 10.0
        bytes_per_second = sample_rate * 1 * 2  # 单声道，16位
        audio_data_size = int(bytes_per_second * duration)
        mock_audio_data = b'\x00' * 44 + b'\x01' * audio_data_size
        
        with patch('ffmpeg.probe', return_value=mock_probe_data), \
             patch('ffmpeg.input') as mock_input:
            
            # Mock FFmpeg管道
            mock_output = MagicMock()
            mock_output.run.return_value = (mock_audio_data, None)
            mock_input.return_value.output.return_value = mock_output
            
            # 执行音频提取
            audio_data = preprocessor.extract_audio('test_video.mp4', duration=10.0)
            
            # 验证返回的AudioData对象
            assert audio_data is not None
            assert isinstance(audio_data, AudioData)
            assert audio_data.sample_rate == 16000
            assert len(audio_data.audio_segments) > 0
            
            # 验证音频分段（每2秒一段，10秒应该有5段）
            assert len(audio_data.audio_segments) == 5
            
            # 验证每个段的时间范围
            for i, segment in enumerate(audio_data.audio_segments):
                assert isinstance(segment, AudioSegment)
                assert segment.start_time == i * 2.0
                assert segment.end_time == min((i + 1) * 2.0, 10.0)
                assert len(segment.audio_data) > 0
    
    def test_extract_audio_no_audio_track(self):
        """测试提取不包含音频轨道的视频"""
        preprocessor = VideoPreprocessor()
        
        # Mock ffmpeg.probe返回值（仅视频流）
        mock_probe_data = {
            'streams': [
                {
                    'codec_type': 'video',
                    'codec_name': 'h264'
                }
            ]
        }
        
        with patch('ffmpeg.probe', return_value=mock_probe_data):
            audio_data = preprocessor.extract_audio('test_video.mp4', duration=10.0)
            
            # 应该返回None
            assert audio_data is None
    
    def test_extract_audio_custom_segment_duration(self):
        """测试自定义音频分段时长"""
        preprocessor = VideoPreprocessor()
        
        mock_probe_data = {
            'streams': [
                {
                    'codec_type': 'audio',
                    'codec_name': 'aac',
                    'sample_rate': '44100'
                }
            ]
        }
        
        # 模拟5秒的音频数据
        sample_rate = 16000
        duration = 5.0
        bytes_per_second = sample_rate * 1 * 2
        audio_data_size = int(bytes_per_second * duration)
        mock_audio_data = b'\x00' * 44 + b'\x01' * audio_data_size
        
        with patch('ffmpeg.probe', return_value=mock_probe_data), \
             patch('ffmpeg.input') as mock_input:
            
            mock_output = MagicMock()
            mock_output.run.return_value = (mock_audio_data, None)
            mock_input.return_value.output.return_value = mock_output
            
            # 使用1秒分段
            audio_data = preprocessor.extract_audio(
                'test_video.mp4',
                duration=5.0,
                segment_duration=1.0
            )
            
            # 5秒视频，1秒分段，应该有5段
            assert len(audio_data.audio_segments) == 5
            
            for i, segment in enumerate(audio_data.audio_segments):
                assert segment.start_time == i * 1.0
                assert segment.end_time == min((i + 1) * 1.0, 5.0)
    
    def test_extract_audio_ffmpeg_error(self):
        """测试FFmpeg音频提取失败"""
        preprocessor = VideoPreprocessor()
        
        mock_probe_data = {
            'streams': [
                {
                    'codec_type': 'audio',
                    'codec_name': 'aac',
                    'sample_rate': '44100'
                }
            ]
        }
        
        with patch('ffmpeg.probe', return_value=mock_probe_data), \
             patch('ffmpeg.input') as mock_input:
            
            # Mock FFmpeg错误
            import ffmpeg
            mock_error = ffmpeg.Error('ffmpeg', '', b'Audio extraction failed')
            mock_output = MagicMock()
            mock_output.run.side_effect = mock_error
            mock_input.return_value.output.return_value = mock_output
            
            with pytest.raises(VideoDecodingError, match="FFmpeg音频提取失败"):
                preprocessor.extract_audio('test_video.mp4', duration=10.0)
    
    def test_extract_audio_normalizes_different_sample_rates(self):
        """不同输入采样率都应归一化为Whisper需要的16kHz单声道。"""
        preprocessor = VideoPreprocessor()
        
        for sample_rate in [16000, 22050, 44100, 48000]:
            mock_probe_data = {
                'streams': [
                    {
                        'codec_type': 'audio',
                        'codec_name': 'aac',
                        'sample_rate': str(sample_rate)
                    }
                ]
            }
            
            duration = 4.0
            bytes_per_second = 16000 * 1 * 2
            audio_data_size = int(bytes_per_second * duration)
            mock_audio_data = b'\x00' * 44 + b'\x01' * audio_data_size
            
            with patch('ffmpeg.probe', return_value=mock_probe_data), \
                 patch('ffmpeg.input') as mock_input:
                
                mock_output = MagicMock()
                mock_output.run.return_value = (mock_audio_data, None)
                mock_input.return_value.output.return_value = mock_output
                
                audio_data = preprocessor.extract_audio('test_video.mp4', duration=duration)
                
                assert audio_data.sample_rate == 16000


class TestSubtitleExtraction:
    """测试字幕提取功能"""
    
    def test_parse_srt_format(self):
        """测试解析SRT格式字幕"""
        preprocessor = VideoPreprocessor()
        
        # 创建临时SRT文件
        srt_content = """1
00:00:00,000 --> 00:00:02,500
这是第一条字幕

2
00:00:02,500 --> 00:00:05,000
这是第二条字幕

3
00:00:05,000 --> 00:00:08,000
这是第三条字幕
包含多行文本
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.srt', delete=False, encoding='utf-8') as f:
            f.write(srt_content)
            srt_path = f.name
        
        try:
            subtitles = preprocessor._parse_srt(srt_path)
            
            assert len(subtitles) == 3
            
            # 验证第一条字幕
            assert subtitles[0].start_time == 0.0
            assert subtitles[0].end_time == 2.5
            assert subtitles[0].text == "这是第一条字幕"
            
            # 验证第二条字幕
            assert subtitles[1].start_time == 2.5
            assert subtitles[1].end_time == 5.0
            assert subtitles[1].text == "这是第二条字幕"
            
            # 验证第三条字幕（多行）
            assert subtitles[2].start_time == 5.0
            assert subtitles[2].end_time == 8.0
            assert "这是第三条字幕" in subtitles[2].text
            assert "包含多行文本" in subtitles[2].text
            
        finally:
            Path(srt_path).unlink(missing_ok=True)
    
    def test_parse_vtt_format(self):
        """测试解析VTT格式字幕"""
        preprocessor = VideoPreprocessor()
        
        # 创建临时VTT文件
        vtt_content = """WEBVTT

00:00:00.000 --> 00:00:02.500
这是第一条字幕

00:00:02.500 --> 00:00:05.000
这是第二条字幕

01:00:05.000 --> 01:00:08.000
这是第三条字幕
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.vtt', delete=False, encoding='utf-8') as f:
            f.write(vtt_content)
            vtt_path = f.name
        
        try:
            subtitles = preprocessor._parse_vtt(vtt_path)
            
            assert len(subtitles) == 3
            
            # 验证第一条字幕
            assert subtitles[0].start_time == 0.0
            assert subtitles[0].end_time == 2.5
            assert subtitles[0].text == "这是第一条字幕"
            
            # 验证第二条字幕
            assert subtitles[1].start_time == 2.5
            assert subtitles[1].end_time == 5.0
            
            # 验证第三条字幕（带小时）
            assert subtitles[2].start_time == 3605.0  # 1小时5秒
            assert subtitles[2].end_time == 3608.0
            
        finally:
            Path(vtt_path).unlink(missing_ok=True)
    
    def test_parse_vtt_without_hours(self):
        """测试解析不带小时的VTT格式"""
        preprocessor = VideoPreprocessor()
        
        vtt_content = """WEBVTT

00:00.000 --> 00:02.500
短格式字幕
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.vtt', delete=False, encoding='utf-8') as f:
            f.write(vtt_content)
            vtt_path = f.name
        
        try:
            subtitles = preprocessor._parse_vtt(vtt_path)
            
            assert len(subtitles) == 1
            assert subtitles[0].start_time == 0.0
            assert subtitles[0].end_time == 2.5
            
        finally:
            Path(vtt_path).unlink(missing_ok=True)
    
    def test_extract_subtitles_external_srt(self):
        """测试提取外部SRT字幕文件"""
        preprocessor = VideoPreprocessor()
        
        srt_content = """1
00:00:00,000 --> 00:00:02,000
测试字幕
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.srt', delete=False, encoding='utf-8') as f:
            f.write(srt_content)
            srt_path = f.name
        
        try:
            subtitles = preprocessor.extract_subtitles('test_video.mp4', subtitle_path=srt_path)
            
            assert len(subtitles) == 1
            assert subtitles[0].text == "测试字幕"
            
        finally:
            Path(srt_path).unlink(missing_ok=True)
    
    def test_extract_subtitles_external_vtt(self):
        """测试提取外部VTT字幕文件"""
        preprocessor = VideoPreprocessor()
        
        vtt_content = """WEBVTT

00:00:00.000 --> 00:00:02.000
测试字幕
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.vtt', delete=False, encoding='utf-8') as f:
            f.write(vtt_content)
            vtt_path = f.name
        
        try:
            subtitles = preprocessor.extract_subtitles('test_video.mp4', subtitle_path=vtt_path)
            
            assert len(subtitles) == 1
            assert subtitles[0].text == "测试字幕"
            
        finally:
            Path(vtt_path).unlink(missing_ok=True)
    
    def test_extract_subtitles_unsupported_format(self):
        """测试不支持的字幕格式"""
        preprocessor = VideoPreprocessor()
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write("不支持的格式")
            txt_path = f.name
        
        try:
            subtitles = preprocessor.extract_subtitles('test_video.mp4', subtitle_path=txt_path)
            
            # 应该返回空列表
            assert subtitles == []
            
        finally:
            Path(txt_path).unlink(missing_ok=True)
    
    def test_extract_subtitles_no_subtitle(self):
        """测试视频不包含字幕"""
        preprocessor = VideoPreprocessor()
        
        mock_probe_data = {
            'streams': [
                {
                    'codec_type': 'video',
                    'codec_name': 'h264'
                }
            ]
        }
        
        with patch('ffmpeg.probe', return_value=mock_probe_data):
            subtitles = preprocessor.extract_subtitles('test_video.mp4')
            
            # 应该返回空列表
            assert subtitles == []
    
    def test_extract_subtitles_embedded(self):
        """测试提取内嵌字幕"""
        preprocessor = VideoPreprocessor()
        
        mock_probe_data = {
            'streams': [
                {
                    'codec_type': 'video',
                    'codec_name': 'h264'
                },
                {
                    'codec_type': 'subtitle',
                    'codec_name': 'subrip'
                }
            ]
        }
        
        srt_content = """1
00:00:00,000 --> 00:00:02,000
内嵌字幕
"""
        
        # 创建真实的临时文件用于测试
        with tempfile.NamedTemporaryFile(mode='w', suffix='.srt', delete=False, encoding='utf-8') as f:
            f.write(srt_content)
            real_temp_path = f.name
        
        try:
            with patch('ffmpeg.probe', return_value=mock_probe_data), \
                 patch('ffmpeg.input') as mock_input:
                
                # Mock FFmpeg输出 - 模拟成功提取字幕到临时文件
                mock_output = MagicMock()
                mock_output.run.return_value = (None, None)
                mock_chain = MagicMock()
                mock_chain.overwrite_output.return_value = mock_output
                mock_input.return_value.output.return_value = mock_chain
                
                # Mock tempfile.NamedTemporaryFile to return our real temp file
                with patch('tempfile.NamedTemporaryFile') as mock_temp:
                    mock_temp_file = MagicMock()
                    mock_temp_file.name = real_temp_path
                    mock_temp_file.__enter__.return_value = mock_temp_file
                    mock_temp_file.__exit__.return_value = None
                    mock_temp.return_value = mock_temp_file
                    
                    subtitles = preprocessor.extract_subtitles('test_video.mp4')
                    
                    assert len(subtitles) == 1
                    assert subtitles[0].text == "内嵌字幕"
                
        finally:
            Path(real_temp_path).unlink(missing_ok=True)
    
    def test_parse_srt_invalid_format(self):
        """测试解析格式错误的SRT文件"""
        preprocessor = VideoPreprocessor()
        
        # 格式错误的SRT内容
        srt_content = """1
无效的时间戳格式
这是字幕文本
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.srt', delete=False, encoding='utf-8') as f:
            f.write(srt_content)
            srt_path = f.name
        
        try:
            subtitles = preprocessor._parse_srt(srt_path)
            
            # 应该跳过无效的字幕块
            assert len(subtitles) == 0
            
        finally:
            Path(srt_path).unlink(missing_ok=True)
    
    def test_parse_vtt_invalid_header(self):
        """测试解析缺少WEBVTT头的VTT文件"""
        preprocessor = VideoPreprocessor()
        
        vtt_content = """00:00:00.000 --> 00:00:02.000
缺少WEBVTT头
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.vtt', delete=False, encoding='utf-8') as f:
            f.write(vtt_content)
            vtt_path = f.name
        
        try:
            with pytest.raises(ValueError, match="无效的VTT文件格式"):
                preprocessor._parse_vtt(vtt_path)
            
        finally:
            Path(vtt_path).unlink(missing_ok=True)
    
    def test_parse_srt_with_empty_text(self):
        """测试解析包含空文本的SRT字幕"""
        preprocessor = VideoPreprocessor()
        
        srt_content = """1
00:00:00,000 --> 00:00:02,000


2
00:00:02,000 --> 00:00:04,000
有效字幕
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.srt', delete=False, encoding='utf-8') as f:
            f.write(srt_content)
            srt_path = f.name
        
        try:
            subtitles = preprocessor._parse_srt(srt_path)
            
            # 应该跳过空文本的字幕
            assert len(subtitles) == 1
            assert subtitles[0].text == "有效字幕"
            
        finally:
            Path(srt_path).unlink(missing_ok=True)


class TestIntegration:
    """集成测试"""
    
    def test_audio_and_subtitle_extraction_together(self):
        """测试同时提取音频和字幕"""
        preprocessor = VideoPreprocessor()
        
        # Mock音频数据
        mock_probe_data = {
            'streams': [
                {
                    'codec_type': 'video',
                    'codec_name': 'h264'
                },
                {
                    'codec_type': 'audio',
                    'codec_name': 'aac',
                    'sample_rate': '44100'
                },
                {
                    'codec_type': 'subtitle',
                    'codec_name': 'subrip'
                }
            ]
        }
        
        duration = 6.0
        sample_rate = 44100
        bytes_per_second = sample_rate * 2 * 2
        audio_data_size = int(bytes_per_second * duration)
        mock_audio_data = b'\x00' * 44 + b'\x01' * audio_data_size
        
        srt_content = """1
00:00:00,000 --> 00:00:02,000
第一条字幕

2
00:00:02,000 --> 00:00:04,000
第二条字幕
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.srt', delete=False, encoding='utf-8') as f:
            f.write(srt_content)
            temp_srt_path = f.name
        
        try:
            with patch('ffmpeg.probe', return_value=mock_probe_data), \
                 patch('ffmpeg.input') as mock_input, \
                 patch('tempfile.NamedTemporaryFile') as mock_temp:
                
                # Mock音频提取
                mock_audio_output = MagicMock()
                mock_audio_output.run.return_value = (mock_audio_data, None)
                
                # Mock字幕提取
                mock_subtitle_output = MagicMock()
                mock_subtitle_output.run.return_value = (None, None)
                
                # Mock临时文件
                mock_temp_file = MagicMock()
                mock_temp_file.name = temp_srt_path
                mock_temp_file.__enter__.return_value = mock_temp_file
                mock_temp.return_value = mock_temp_file
                
                def mock_input_side_effect(path):
                    mock_obj = MagicMock()
                    mock_obj.output.return_value = mock_audio_output
                    mock_obj.output.return_value.overwrite_output.return_value = mock_subtitle_output
                    return mock_obj
                
                mock_input.side_effect = mock_input_side_effect
                
                # 提取音频
                audio_data = preprocessor.extract_audio('test_video.mp4', duration=duration)
                
                # 提取字幕
                subtitles = preprocessor.extract_subtitles('test_video.mp4')
                
                # 验证音频
                assert audio_data is not None
                assert len(audio_data.audio_segments) == 3  # 6秒，每2秒一段
                
                # 验证字幕
                assert len(subtitles) == 2
                assert subtitles[0].text == "第一条字幕"
                assert subtitles[1].text == "第二条字幕"
                
        finally:
            Path(temp_srt_path).unlink(missing_ok=True)
