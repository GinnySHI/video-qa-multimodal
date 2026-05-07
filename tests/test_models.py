"""
数据模型单元测试
"""

import pytest
from datetime import datetime
from uuid import UUID, uuid4

from src.models import (
    Video, VideoStatus, VideoMetadata, Resolution,
    FeatureVector, Modality,
    Question, Answer, VideoSegment,
    Frame, AudioData, AudioSegment, Subtitle
)


class TestVideoModels:
    """视频模型测试"""
    
    def test_resolution_valid(self):
        """测试有效的分辨率"""
        resolution = Resolution(width=1920, height=1080)
        assert resolution.width == 1920
        assert resolution.height == 1080
    
    def test_resolution_invalid_width(self):
        """测试无效的宽度（必须大于0）"""
        with pytest.raises(ValueError):
            Resolution(width=0, height=1080)
    
    def test_resolution_invalid_height(self):
        """测试无效的高度（必须大于0）"""
        with pytest.raises(ValueError):
            Resolution(width=1920, height=-1)
    
    def test_video_metadata_valid(self):
        """测试有效的视频元数据"""
        metadata = VideoMetadata(
            fps=30.0,
            codec="h264",
            bitrate=5000000,
            has_audio=True,
            has_subtitles=False,
            language="zh"
        )
        assert metadata.fps == 30.0
        assert metadata.codec == "h264"
        assert metadata.has_audio is True
        assert metadata.has_subtitles is False
    
    def test_video_metadata_invalid_fps(self):
        """测试无效的帧率（必须大于0）"""
        with pytest.raises(ValueError):
            VideoMetadata(fps=0, codec="h264", bitrate=5000000)
    
    def test_video_status_enum(self):
        """测试视频状态枚举"""
        assert VideoStatus.UPLOADING == "UPLOADING"
        assert VideoStatus.PROCESSING == "PROCESSING"
        assert VideoStatus.READY == "READY"
        assert VideoStatus.FAILED == "FAILED"
    
    def test_video_valid(self):
        """测试有效的视频模型"""
        video = Video(
            filename="test.mp4",
            duration=120.5,
            resolution=Resolution(width=1920, height=1080),
            format="mp4",
            status=VideoStatus.READY
        )
        assert video.filename == "test.mp4"
        assert video.duration == 120.5
        assert video.status == VideoStatus.READY
        assert isinstance(video.id, UUID)
        assert isinstance(video.upload_time, datetime)
    
    def test_video_invalid_filename(self):
        """测试无效的文件名（不能为空）"""
        with pytest.raises(ValueError):
            Video(
                filename="",
                duration=120.5,
                resolution=Resolution(width=1920, height=1080),
                format="mp4"
            )
    
    def test_video_invalid_duration(self):
        """测试无效的时长（必须大于0）"""
        with pytest.raises(ValueError):
            Video(
                filename="test.mp4",
                duration=0,
                resolution=Resolution(width=1920, height=1080),
                format="mp4"
            )
    
    def test_video_default_status(self):
        """测试视频默认状态为UPLOADING"""
        video = Video(
            filename="test.mp4",
            duration=120.5,
            resolution=Resolution(width=1920, height=1080),
            format="mp4"
        )
        assert video.status == VideoStatus.UPLOADING
    
    def test_video_with_metadata(self):
        """测试带元数据的视频"""
        metadata = VideoMetadata(
            fps=30.0,
            codec="h264",
            bitrate=5000000,
            has_audio=True,
            has_subtitles=True,
            language="zh"
        )
        video = Video(
            filename="test.mp4",
            duration=120.5,
            resolution=Resolution(width=1920, height=1080),
            format="mp4",
            metadata=metadata
        )
        assert video.metadata is not None
        assert video.metadata.fps == 30.0
        assert video.metadata.has_audio is True


class TestFeatureModels:
    """特征模型测试"""
    
    def test_modality_enum(self):
        """测试模态类型枚举"""
        assert Modality.VISUAL == "VISUAL"
        assert Modality.AUDIO == "AUDIO"
        assert Modality.TEXT == "TEXT"
        assert Modality.MULTIMODAL == "MULTIMODAL"
    
    def test_feature_vector_valid(self):
        """测试有效的特征向量"""
        video_id = uuid4()
        feature = FeatureVector(
            video_id=video_id,
            timestamp=10.5,
            embedding=[0.1, 0.2, 0.3, 0.4],
            modality=Modality.VISUAL
        )
        assert feature.video_id == video_id
        assert feature.timestamp == 10.5
        assert len(feature.embedding) == 4
        assert feature.modality == Modality.VISUAL
        assert isinstance(feature.id, UUID)
    
    def test_feature_vector_invalid_timestamp(self):
        """测试无效的时间戳（必须>=0）"""
        with pytest.raises(ValueError):
            FeatureVector(
                video_id=uuid4(),
                timestamp=-1.0,
                embedding=[0.1, 0.2],
                modality=Modality.VISUAL
            )
    
    def test_feature_vector_with_metadata(self):
        """测试带元数据的特征向量"""
        feature = FeatureVector(
            video_id=uuid4(),
            timestamp=10.5,
            embedding=[0.1, 0.2, 0.3],
            modality=Modality.VISUAL,
            metadata={"frame_index": "45", "quality": "high"}
        )
        assert feature.metadata is not None
        assert feature.metadata["frame_index"] == "45"


class TestQuestionAnswerModels:
    """问答模型测试"""
    
    def test_question_valid(self):
        """测试有效的问题"""
        video_id = uuid4()
        question = Question(
            video_id=video_id,
            text="视频中的主角在做什么？",
            language="zh"
        )
        assert question.video_id == video_id
        assert question.text == "视频中的主角在做什么？"
        assert question.language == "zh"
        assert isinstance(question.id, UUID)
        assert isinstance(question.timestamp, datetime)
    
    def test_question_invalid_length_too_short(self):
        """测试问题长度过短（最少10字符）"""
        with pytest.raises(ValueError):
            Question(
                video_id=uuid4(),
                text="太短了",
                language="zh"
            )
    
    def test_question_invalid_length_too_long(self):
        """测试问题长度过长（最多500字符）"""
        with pytest.raises(ValueError):
            Question(
                video_id=uuid4(),
                text="a" * 501,
                language="zh"
            )
    
    def test_question_empty_text(self):
        """测试空问题文本"""
        with pytest.raises(ValueError):
            Question(
                video_id=uuid4(),
                text="          ",
                language="zh"
            )
    
    def test_question_text_stripped(self):
        """测试问题文本会被去除首尾空白"""
        question = Question(
            video_id=uuid4(),
            text="  视频中的主角在做什么？  ",
            language="zh"
        )
        assert question.text == "视频中的主角在做什么？"
    
    def test_video_segment_valid(self):
        """测试有效的视频片段"""
        segment = VideoSegment(
            video_id=uuid4(),
            start_time=10.0,
            end_time=15.0,
            transcript="这是一段字幕",
            relevance_score=0.85
        )
        assert segment.start_time == 10.0
        assert segment.end_time == 15.0
        assert segment.relevance_score == 0.85
    
    def test_video_segment_invalid_time_range(self):
        """测试无效的时间范围（结束时间必须大于起始时间）"""
        with pytest.raises(ValueError):
            VideoSegment(
                video_id=uuid4(),
                start_time=15.0,
                end_time=10.0,
                relevance_score=0.85
            )
    
    def test_video_segment_invalid_relevance_score(self):
        """测试无效的相关度分数（必须在0-1之间）"""
        with pytest.raises(ValueError):
            VideoSegment(
                video_id=uuid4(),
                start_time=10.0,
                end_time=15.0,
                relevance_score=1.5
            )
    
    def test_answer_valid(self):
        """测试有效的答案"""
        segment = VideoSegment(
            video_id=uuid4(),
            start_time=10.0,
            end_time=15.0,
            relevance_score=0.85
        )
        answer = Answer(
            text="主角正在公园里跑步",
            confidence=0.9,
            relevant_segments=[segment],
            reasoning="基于视频10-15秒的内容分析"
        )
        assert answer.text == "主角正在公园里跑步"
        assert answer.confidence == 0.9
        assert len(answer.relevant_segments) == 1
        assert answer.reasoning is not None
    
    def test_answer_invalid_confidence(self):
        """测试无效的置信度（必须在0-1之间）"""
        with pytest.raises(ValueError):
            Answer(
                text="答案",
                confidence=1.5,
                relevant_segments=[]
            )
    
    def test_answer_empty_segments(self):
        """测试空的相关片段列表"""
        answer = Answer(
            text="未找到相关内容",
            confidence=0.0,
            relevant_segments=[]
        )
        assert len(answer.relevant_segments) == 0


class TestPreprocessingModels:
    """预处理模型测试"""
    
    def test_frame_valid(self):
        """测试有效的视频帧"""
        frame = Frame(
            timestamp=1.5,
            image_data=b"fake_image_data",
            frame_index=45
        )
        assert frame.timestamp == 1.5
        assert frame.image_data == b"fake_image_data"
        assert frame.frame_index == 45
    
    def test_frame_invalid_timestamp(self):
        """测试无效的时间戳（必须>=0）"""
        with pytest.raises(ValueError):
            Frame(
                timestamp=-1.0,
                image_data=b"fake_image_data",
                frame_index=0
            )
    
    def test_frame_empty_image_data(self):
        """测试空的图像数据"""
        with pytest.raises(ValueError):
            Frame(
                timestamp=1.5,
                image_data=b"",
                frame_index=45
            )
    
    def test_frame_invalid_frame_index(self):
        """测试无效的帧索引（必须>=0）"""
        with pytest.raises(ValueError):
            Frame(
                timestamp=1.5,
                image_data=b"fake_image_data",
                frame_index=-1
            )
    
    def test_audio_segment_valid(self):
        """测试有效的音频片段"""
        segment = AudioSegment(
            start_time=0.0,
            end_time=5.0,
            audio_data=b"fake_audio_data"
        )
        assert segment.start_time == 0.0
        assert segment.end_time == 5.0
        assert segment.audio_data == b"fake_audio_data"
    
    def test_audio_segment_invalid_time_range(self):
        """测试无效的时间范围"""
        with pytest.raises(ValueError):
            AudioSegment(
                start_time=5.0,
                end_time=0.0,
                audio_data=b"fake_audio_data"
            )
    
    def test_audio_segment_empty_data(self):
        """测试空的音频数据"""
        with pytest.raises(ValueError):
            AudioSegment(
                start_time=0.0,
                end_time=5.0,
                audio_data=b""
            )
    
    def test_audio_data_valid(self):
        """测试有效的音频数据"""
        segment1 = AudioSegment(
            start_time=0.0,
            end_time=5.0,
            audio_data=b"fake_audio_data_1"
        )
        segment2 = AudioSegment(
            start_time=5.0,
            end_time=10.0,
            audio_data=b"fake_audio_data_2"
        )
        audio_data = AudioData(
            sample_rate=44100,
            audio_segments=[segment1, segment2]
        )
        assert audio_data.sample_rate == 44100
        assert len(audio_data.audio_segments) == 2
    
    def test_audio_data_invalid_sample_rate(self):
        """测试无效的采样率（必须>0）"""
        with pytest.raises(ValueError):
            AudioData(
                sample_rate=0,
                audio_segments=[]
            )
    
    def test_audio_data_empty_segments(self):
        """测试空的音频片段列表"""
        audio_data = AudioData(
            sample_rate=44100,
            audio_segments=[]
        )
        assert len(audio_data.audio_segments) == 0
    
    def test_subtitle_valid(self):
        """测试有效的字幕"""
        subtitle = Subtitle(
            start_time=0.0,
            end_time=2.5,
            text="这是一段字幕文本"
        )
        assert subtitle.start_time == 0.0
        assert subtitle.end_time == 2.5
        assert subtitle.text == "这是一段字幕文本"
    
    def test_subtitle_invalid_time_range(self):
        """测试无效的时间范围"""
        with pytest.raises(ValueError):
            Subtitle(
                start_time=2.5,
                end_time=0.0,
                text="字幕文本"
            )
    
    def test_subtitle_empty_text(self):
        """测试空的字幕文本"""
        with pytest.raises(ValueError):
            Subtitle(
                start_time=0.0,
                end_time=2.5,
                text="   "
            )
    
    def test_subtitle_text_stripped(self):
        """测试字幕文本会被去除首尾空白"""
        subtitle = Subtitle(
            start_time=0.0,
            end_time=2.5,
            text="  这是一段字幕文本  "
        )
        assert subtitle.text == "这是一段字幕文本"


class TestModelSerialization:
    """模型序列化测试"""
    
    def test_video_json_serialization(self):
        """测试视频模型JSON序列化"""
        video = Video(
            filename="test.mp4",
            duration=120.5,
            resolution=Resolution(width=1920, height=1080),
            format="mp4"
        )
        json_data = video.model_dump()
        assert json_data["filename"] == "test.mp4"
        assert json_data["duration"] == 120.5
        assert json_data["resolution"]["width"] == 1920
    
    def test_feature_vector_json_serialization(self):
        """测试特征向量JSON序列化"""
        feature = FeatureVector(
            video_id=uuid4(),
            timestamp=10.5,
            embedding=[0.1, 0.2, 0.3],
            modality=Modality.VISUAL
        )
        json_data = feature.model_dump()
        assert json_data["timestamp"] == 10.5
        assert json_data["modality"] == "VISUAL"
        assert len(json_data["embedding"]) == 3
    
    def test_answer_json_serialization(self):
        """测试答案JSON序列化"""
        segment = VideoSegment(
            video_id=uuid4(),
            start_time=10.0,
            end_time=15.0,
            relevance_score=0.85
        )
        answer = Answer(
            text="答案文本",
            confidence=0.9,
            relevant_segments=[segment]
        )
        json_data = answer.model_dump()
        assert json_data["text"] == "答案文本"
        assert json_data["confidence"] == 0.9
        assert len(json_data["relevant_segments"]) == 1
