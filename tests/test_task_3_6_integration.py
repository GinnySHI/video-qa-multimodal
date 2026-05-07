"""
Task 3.6 集成测试 - 音频和字幕提取
验证音频和字幕提取功能在真实场景下的工作情况
"""

import pytest
from pathlib import Path
import tempfile

from src.video_preprocessor.preprocessor import VideoPreprocessor
from src.models.preprocessing import AudioData, Subtitle


class TestTask36Integration:
    """Task 3.6 集成测试"""
    
    def test_audio_extraction_requirements(self):
        """
        验证需求 2.5: WHEN 视频包含音频轨道 THEN THE Video_Preprocessor SHALL 提取音频数据并分段
        
        测试要点：
        1. 检测音频轨道
        2. 提取音频数据
        3. 按2秒分段
        4. 返回AudioData对象
        """
        preprocessor = VideoPreprocessor()
        
        # 使用mock测试（实际项目中应使用真实测试视频）
        from unittest.mock import patch, MagicMock
        
        mock_probe_data = {
            'streams': [
                {
                    'codec_type': 'audio',
                    'codec_name': 'aac',
                    'sample_rate': '44100'
                }
            ]
        }
        
        # 模拟6秒的音频
        duration = 6.0
        sample_rate = 44100
        bytes_per_second = sample_rate * 2 * 2
        audio_data_size = int(bytes_per_second * duration)
        mock_audio_data = b'\x00' * 44 + b'\x01' * audio_data_size
        
        with patch('ffmpeg.probe', return_value=mock_probe_data), \
             patch('ffmpeg.input') as mock_input:
            
            mock_output = MagicMock()
            mock_output.run.return_value = (mock_audio_data, None)
            mock_input.return_value.output.return_value = mock_output
            
            # 执行音频提取
            audio_data = preprocessor.extract_audio('test_video.mp4', duration=duration)
            
            # 验证需求 2.5
            assert audio_data is not None, "应该成功提取音频数据"
            assert isinstance(audio_data, AudioData), "应该返回AudioData对象"
            assert len(audio_data.audio_segments) == 3, "6秒视频应该分为3段（每2秒一段）"
            
            # 验证每段的时间范围
            for i, segment in enumerate(audio_data.audio_segments):
                expected_start = i * 2.0
                expected_end = min((i + 1) * 2.0, duration)
                assert segment.start_time == expected_start, f"段{i}起始时间应为{expected_start}"
                assert segment.end_time == expected_end, f"段{i}结束时间应为{expected_end}"
                assert len(segment.audio_data) > 0, f"段{i}应包含音频数据"
    
    def test_subtitle_extraction_srt_requirements(self):
        """
        验证需求 2.6: WHEN 视频包含字幕 THEN THE Video_Preprocessor SHALL 解析字幕文件（支持SRT、VTT格式）
        
        测试要点：
        1. 解析SRT格式字幕
        2. 提取字幕文本和时间戳
        3. 返回Subtitle对象列表
        """
        preprocessor = VideoPreprocessor()
        
        # 创建测试SRT文件
        srt_content = """1
00:00:00,000 --> 00:00:02,500
第一条字幕内容

2
00:00:02,500 --> 00:00:05,000
第二条字幕内容

3
00:00:05,000 --> 00:00:08,000
第三条字幕内容
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.srt', delete=False, encoding='utf-8') as f:
            f.write(srt_content)
            srt_path = f.name
        
        try:
            # 执行字幕提取
            subtitles = preprocessor.extract_subtitles('test_video.mp4', subtitle_path=srt_path)
            
            # 验证需求 2.6 - SRT格式支持
            assert len(subtitles) == 3, "应该解析出3条字幕"
            
            # 验证第一条字幕
            assert subtitles[0].start_time == 0.0
            assert subtitles[0].end_time == 2.5
            assert subtitles[0].text == "第一条字幕内容"
            
            # 验证第二条字幕
            assert subtitles[1].start_time == 2.5
            assert subtitles[1].end_time == 5.0
            assert subtitles[1].text == "第二条字幕内容"
            
            # 验证第三条字幕
            assert subtitles[2].start_time == 5.0
            assert subtitles[2].end_time == 8.0
            assert subtitles[2].text == "第三条字幕内容"
            
        finally:
            Path(srt_path).unlink(missing_ok=True)
    
    def test_subtitle_extraction_vtt_requirements(self):
        """
        验证需求 2.6: WHEN 视频包含字幕 THEN THE Video_Preprocessor SHALL 解析字幕文件（支持SRT、VTT格式）
        
        测试要点：
        1. 解析VTT格式字幕
        2. 提取字幕文本和时间戳
        3. 返回Subtitle对象列表
        """
        preprocessor = VideoPreprocessor()
        
        # 创建测试VTT文件
        vtt_content = """WEBVTT

00:00:00.000 --> 00:00:02.500
第一条VTT字幕

00:00:02.500 --> 00:00:05.000
第二条VTT字幕
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.vtt', delete=False, encoding='utf-8') as f:
            f.write(vtt_content)
            vtt_path = f.name
        
        try:
            # 执行字幕提取
            subtitles = preprocessor.extract_subtitles('test_video.mp4', subtitle_path=vtt_path)
            
            # 验证需求 2.6 - VTT格式支持
            assert len(subtitles) == 2, "应该解析出2条字幕"
            
            # 验证字幕内容
            assert subtitles[0].start_time == 0.0
            assert subtitles[0].end_time == 2.5
            assert subtitles[0].text == "第一条VTT字幕"
            
            assert subtitles[1].start_time == 2.5
            assert subtitles[1].end_time == 5.0
            assert subtitles[1].text == "第二条VTT字幕"
            
        finally:
            Path(vtt_path).unlink(missing_ok=True)
    
    def test_no_audio_track(self):
        """
        测试视频不包含音频轨道的情况
        
        验证：当视频没有音频时，extract_audio应返回None
        """
        preprocessor = VideoPreprocessor()
        
        from unittest.mock import patch
        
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
            
            assert audio_data is None, "没有音频轨道时应返回None"
    
    def test_no_subtitles(self):
        """
        测试视频不包含字幕的情况
        
        验证：当视频没有字幕时，extract_subtitles应返回空列表
        """
        preprocessor = VideoPreprocessor()
        
        from unittest.mock import patch
        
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
            
            assert subtitles == [], "没有字幕时应返回空列表"
    
    def test_audio_segment_duration_2_seconds(self):
        """
        验证音频分段时长为2秒（需求规定）
        
        测试不同时长的视频，验证分段逻辑正确
        """
        preprocessor = VideoPreprocessor()
        
        from unittest.mock import patch, MagicMock
        
        test_cases = [
            (4.0, 2),   # 4秒视频 -> 2段
            (6.0, 3),   # 6秒视频 -> 3段
            (10.0, 5),  # 10秒视频 -> 5段
            (5.0, 3),   # 5秒视频 -> 3段（最后一段1秒）
        ]
        
        for duration, expected_segments in test_cases:
            mock_probe_data = {
                'streams': [
                    {
                        'codec_type': 'audio',
                        'codec_name': 'aac',
                        'sample_rate': '44100'
                    }
                ]
            }
            
            sample_rate = 44100
            bytes_per_second = sample_rate * 2 * 2
            audio_data_size = int(bytes_per_second * duration)
            mock_audio_data = b'\x00' * 44 + b'\x01' * audio_data_size
            
            with patch('ffmpeg.probe', return_value=mock_probe_data), \
                 patch('ffmpeg.input') as mock_input:
                
                mock_output = MagicMock()
                mock_output.run.return_value = (mock_audio_data, None)
                mock_input.return_value.output.return_value = mock_output
                
                audio_data = preprocessor.extract_audio('test_video.mp4', duration=duration)
                
                assert len(audio_data.audio_segments) == expected_segments, \
                    f"{duration}秒视频应分为{expected_segments}段，实际{len(audio_data.audio_segments)}段"
    
    def test_subtitle_time_parsing_accuracy(self):
        """
        验证字幕时间戳解析的准确性
        
        测试各种时间格式的正确解析
        """
        preprocessor = VideoPreprocessor()
        
        # 测试SRT格式的时间解析
        srt_content = """1
00:00:00,000 --> 00:00:02,500
字幕1

2
00:01:30,250 --> 00:01:35,750
字幕2

3
01:00:00,000 --> 01:00:05,000
字幕3
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.srt', delete=False, encoding='utf-8') as f:
            f.write(srt_content)
            srt_path = f.name
        
        try:
            subtitles = preprocessor._parse_srt(srt_path)
            
            # 验证时间解析准确性
            assert subtitles[0].start_time == 0.0
            assert subtitles[0].end_time == 2.5
            
            assert subtitles[1].start_time == 90.25  # 1分30.25秒
            assert subtitles[1].end_time == 95.75    # 1分35.75秒
            
            assert subtitles[2].start_time == 3600.0  # 1小时
            assert subtitles[2].end_time == 3605.0    # 1小时5秒
            
        finally:
            Path(srt_path).unlink(missing_ok=True)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
