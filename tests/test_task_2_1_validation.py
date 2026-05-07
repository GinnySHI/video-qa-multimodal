"""
Task 2.1 验证测试 - 验证所有核心数据模型是否符合需求
"""

import pytest
from uuid import uuid4

from src.models import (
    Video, VideoStatus, VideoMetadata, Resolution,
    FeatureVector, Modality,
    Question, Answer, VideoSegment,
    Frame, AudioData, AudioSegment, Subtitle
)


class TestTask21Requirements:
    """验证Task 2.1的所有需求"""
    
    def test_requirement_1_4_video_id_generation(self):
        """需求 1.4: 视频上传成功时生成唯一的视频ID"""
        video1 = Video(
            filename="test1.mp4",
            duration=120.5,
            resolution=Resolution(width=1920, height=1080),
            format="mp4"
        )
        video2 = Video(
            filename="test2.mp4",
            duration=120.5,
            resolution=Resolution(width=1920, height=1080),
            format="mp4"
        )
        # 验证每个视频都有唯一的ID
        assert video1.id != video2.id
        # 验证ID是UUID类型
        assert str(video1.id)  # 可以转换为字符串
    
    def test_requirement_1_5_video_status_uploading(self):
        """需求 1.5: 视频上传成功时状态设置为UPLOADING"""
        video = Video(
            filename="test.mp4",
            duration=120.5,
            resolution=Resolution(width=1920, height=1080),
            format="mp4"
        )
        assert video.status == VideoStatus.UPLOADING
    
    def test_requirement_2_2_video_metadata_extraction(self):
        """需求 2.2: 提取视频元数据（时长、分辨率、帧率、编码格式）"""
        metadata = VideoMetadata(
            fps=30.0,
            codec="h264",
            bitrate=5000000,
            has_audio=True,
            has_subtitles=False
        )
        video = Video(
            filename="test.mp4",
            duration=120.5,
            resolution=Resolution(width=1920, height=1080),
            format="mp4",
            metadata=metadata
        )
        # 验证所有元数据字段都存在
        assert video.duration == 120.5
        assert video.resolution.width == 1920
        assert video.resolution.height == 1080
        assert video.metadata.fps == 30.0
        assert video.metadata.codec == "h264"
    
    def test_requirement_18_1_video_status_return(self):
        """需求 18.1: 返回视频ID和处理状态"""
        video = Video(
            filename="test.mp4",
            duration=120.5,
            resolution=Resolution(width=1920, height=1080),
            format="mp4",
            status=VideoStatus.PROCESSING
        )
        # 验证可以获取视频ID和状态
        assert video.id is not None
        assert video.status in [VideoStatus.UPLOADING, VideoStatus.PROCESSING, 
                                VideoStatus.READY, VideoStatus.FAILED]
    
    def test_requirement_18_5_video_status_enum(self):
        """需求 18.5: 返回当前处理状态（UPLOADING、PROCESSING、READY、FAILED）"""
        # 验证所有状态都存在
        assert VideoStatus.UPLOADING == "UPLOADING"
        assert VideoStatus.PROCESSING == "PROCESSING"
        assert VideoStatus.READY == "READY"
        assert VideoStatus.FAILED == "FAILED"
        
        # 验证可以设置所有状态
        video = Video(
            filename="test.mp4",
            duration=120.5,
            resolution=Resolution(width=1920, height=1080),
            format="mp4"
        )
        video.status = VideoStatus.PROCESSING
        assert video.status == VideoStatus.PROCESSING
        video.status = VideoStatus.READY
        assert video.status == VideoStatus.READY
        video.status = VideoStatus.FAILED
        assert video.status == VideoStatus.FAILED


class TestVideoModelComplete:
    """验证Video数据模型完整性"""
    
    def test_video_has_all_required_fields(self):
        """验证Video模型包含所有必需字段"""
        video = Video(
            filename="test.mp4",
            duration=120.5,
            resolution=Resolution(width=1920, height=1080),
            format="mp4"
        )
        # 验证所有字段都存在
        assert hasattr(video, 'id')
        assert hasattr(video, 'filename')
        assert hasattr(video, 'duration')
        assert hasattr(video, 'resolution')
        assert hasattr(video, 'status')
        assert hasattr(video, 'metadata')


class TestVideoMetadataComplete:
    """验证VideoMetadata模型完整性"""
    
    def test_video_metadata_has_all_fields(self):
        """验证VideoMetadata包含所有必需字段"""
        metadata = VideoMetadata(
            fps=30.0,
            codec="h264",
            bitrate=5000000,
            has_audio=True,
            has_subtitles=False
        )
        # 验证所有字段都存在
        assert hasattr(metadata, 'fps')
        assert hasattr(metadata, 'codec')
        assert hasattr(metadata, 'bitrate')
        assert hasattr(metadata, 'has_audio')
        assert hasattr(metadata, 'has_subtitles')


class TestFrameModelComplete:
    """验证Frame数据结构完整性"""
    
    def test_frame_has_all_fields(self):
        """验证Frame包含所有必需字段"""
        frame = Frame(
            timestamp=1.5,
            image_data=b"fake_image_data",
            frame_index=45
        )
        # 验证所有字段都存在
        assert hasattr(frame, 'timestamp')
        assert hasattr(frame, 'image_data')
        assert hasattr(frame, 'frame_index')


class TestAudioDataComplete:
    """验证AudioData数据结构完整性"""
    
    def test_audio_data_has_all_fields(self):
        """验证AudioData包含所有必需字段"""
        audio_data = AudioData(
            sample_rate=44100,
            audio_segments=[]
        )
        # 验证所有字段都存在
        assert hasattr(audio_data, 'sample_rate')
        assert hasattr(audio_data, 'audio_segments')


class TestSubtitleComplete:
    """验证Subtitle数据结构完整性"""
    
    def test_subtitle_has_all_fields(self):
        """验证Subtitle包含所有必需字段"""
        subtitle = Subtitle(
            start_time=0.0,
            end_time=2.5,
            text="字幕文本"
        )
        # 验证所有字段都存在
        assert hasattr(subtitle, 'start_time')
        assert hasattr(subtitle, 'end_time')
        assert hasattr(subtitle, 'text')


class TestFeatureVectorComplete:
    """验证FeatureVector模型完整性"""
    
    def test_feature_vector_has_all_fields(self):
        """验证FeatureVector包含所有必需字段"""
        feature = FeatureVector(
            video_id=uuid4(),
            timestamp=10.5,
            embedding=[0.1, 0.2, 0.3],
            modality=Modality.VISUAL
        )
        # 验证所有字段都存在
        assert hasattr(feature, 'id')
        assert hasattr(feature, 'video_id')
        assert hasattr(feature, 'timestamp')
        assert hasattr(feature, 'embedding')
        assert hasattr(feature, 'modality')


class TestQuestionModelComplete:
    """验证Question模型完整性"""
    
    def test_question_has_all_fields(self):
        """验证Question包含所有必需字段"""
        question = Question(
            video_id=uuid4(),
            text="视频中的主角在做什么？"
        )
        # 验证所有字段都存在
        assert hasattr(question, 'id')
        assert hasattr(question, 'video_id')
        assert hasattr(question, 'text')
        assert hasattr(question, 'timestamp')
        assert hasattr(question, 'user_id')
        assert hasattr(question, 'language')


class TestAnswerModelComplete:
    """验证Answer模型完整性"""
    
    def test_answer_has_all_fields(self):
        """验证Answer包含所有必需字段"""
        answer = Answer(
            text="答案文本",
            confidence=0.9,
            relevant_segments=[],
            reasoning="推理过程"
        )
        # 验证所有字段都存在
        assert hasattr(answer, 'text')
        assert hasattr(answer, 'confidence')
        assert hasattr(answer, 'relevant_segments')
        assert hasattr(answer, 'reasoning')


class TestPydanticValidation:
    """验证使用Pydantic进行数据验证和序列化"""
    
    def test_pydantic_validation_works(self):
        """验证Pydantic数据验证功能"""
        # 测试有效数据
        video = Video(
            filename="test.mp4",
            duration=120.5,
            resolution=Resolution(width=1920, height=1080),
            format="mp4"
        )
        assert video.filename == "test.mp4"
        
        # 测试无效数据会抛出异常
        with pytest.raises(ValueError):
            Video(
                filename="",  # 空文件名应该失败
                duration=120.5,
                resolution=Resolution(width=1920, height=1080),
                format="mp4"
            )
    
    def test_pydantic_serialization_works(self):
        """验证Pydantic序列化功能"""
        video = Video(
            filename="test.mp4",
            duration=120.5,
            resolution=Resolution(width=1920, height=1080),
            format="mp4"
        )
        # 测试model_dump（序列化为字典）
        data = video.model_dump()
        assert isinstance(data, dict)
        assert data['filename'] == "test.mp4"
        
        # 测试model_dump_json（序列化为JSON字符串）
        json_str = video.model_dump_json()
        assert isinstance(json_str, str)
        assert "test.mp4" in json_str
