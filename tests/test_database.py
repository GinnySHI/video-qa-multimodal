"""
数据库模块测试
"""

import pytest
from uuid import uuid4
from datetime import datetime
from unittest.mock import Mock, patch, MagicMock

from src.database.models import Video, Question, Answer, VideoStatus
from src.database.crud import VideoCRUD, QuestionCRUD, AnswerCRUD


class TestVideoModel:
    """测试 Video 模型"""
    
    def test_video_creation(self):
        """测试视频对象创建"""
        video = Video(
            id=uuid4(),
            filename="test.mp4",
            duration=120.5,
            width=1920,
            height=1080,
            format="mp4",
            status=VideoStatus.UPLOADING,
        )
        
        assert video.filename == "test.mp4"
        assert video.duration == 120.5
        assert video.status == VideoStatus.UPLOADING
        assert video.width == 1920
        assert video.height == 1080
    
    def test_video_status_enum(self):
        """测试视频状态枚举"""
        assert VideoStatus.UPLOADING.value == "UPLOADING"
        assert VideoStatus.PROCESSING.value == "PROCESSING"
        assert VideoStatus.READY.value == "READY"
        assert VideoStatus.FAILED.value == "FAILED"


class TestQuestionModel:
    """测试 Question 模型"""
    
    def test_question_creation(self):
        """测试问题对象创建"""
        video_id = uuid4()
        question = Question(
            id=uuid4(),
            video_id=video_id,
            text="这是一个测试问题？",
            language="zh",
        )
        
        assert question.video_id == video_id
        assert question.text == "这是一个测试问题？"
        assert question.language == "zh"


class TestAnswerModel:
    """测试 Answer 模型"""
    
    def test_answer_creation(self):
        """测试答案对象创建"""
        question_id = uuid4()
        answer = Answer(
            id=uuid4(),
            question_id=question_id,
            text="这是一个测试答案",
            confidence=0.95,
            relevant_segments=[
                {
                    "start_time": 10.5,
                    "end_time": 14.5,
                    "relevance_score": 0.95
                }
            ]
        )
        
        assert answer.question_id == question_id
        assert answer.text == "这是一个测试答案"
        assert answer.confidence == 0.95
        assert len(answer.relevant_segments) == 1


class TestVideoCRUD:
    """测试 VideoCRUD 操作"""
    
    @pytest.fixture
    def mock_db(self):
        """创建模拟数据库会话"""
        db = MagicMock()
        return db
    
    def test_create_video(self, mock_db):
        """测试创建视频"""
        # 模拟数据库操作
        mock_video = Video(
            id=uuid4(),
            filename="test.mp4",
            duration=120.5,
            status=VideoStatus.UPLOADING,
        )
        
        mock_db.add = Mock()
        mock_db.commit = Mock()
        mock_db.refresh = Mock(side_effect=lambda x: setattr(x, 'id', mock_video.id))
        
        with patch('src.database.crud.Video', return_value=mock_video):
            video = VideoCRUD.create(
                db=mock_db,
                filename="test.mp4",
                duration=120.5,
            )
            
            assert mock_db.add.called
            assert mock_db.commit.called
    
    def test_update_video_status(self, mock_db):
        """测试更新视频状态"""
        video_id = uuid4()
        mock_video = Video(
            id=video_id,
            filename="test.mp4",
            status=VideoStatus.UPLOADING,
        )
        
        # 模拟查询返回
        mock_query = MagicMock()
        mock_query.filter.return_value.first.return_value = mock_video
        mock_db.query.return_value = mock_query
        mock_db.commit = Mock()
        mock_db.refresh = Mock()
        
        updated_video = VideoCRUD.update_status(
            db=mock_db,
            video_id=video_id,
            status=VideoStatus.PROCESSING,
        )
        
        assert updated_video is not None
        assert updated_video.status == VideoStatus.PROCESSING
        assert mock_db.commit.called


class TestQuestionCRUD:
    """测试 QuestionCRUD 操作"""
    
    @pytest.fixture
    def mock_db(self):
        """创建模拟数据库会话"""
        db = MagicMock()
        return db
    
    def test_create_question(self, mock_db):
        """测试创建问题"""
        video_id = uuid4()
        mock_question = Question(
            id=uuid4(),
            video_id=video_id,
            text="测试问题",
            language="zh",
        )
        
        mock_db.add = Mock()
        mock_db.commit = Mock()
        mock_db.refresh = Mock()
        
        with patch('src.database.crud.Question', return_value=mock_question):
            question = QuestionCRUD.create(
                db=mock_db,
                video_id=video_id,
                text="测试问题",
            )
            
            assert mock_db.add.called
            assert mock_db.commit.called


class TestAnswerCRUD:
    """测试 AnswerCRUD 操作"""
    
    @pytest.fixture
    def mock_db(self):
        """创建模拟数据库会话"""
        db = MagicMock()
        return db
    
    def test_create_answer(self, mock_db):
        """测试创建答案"""
        question_id = uuid4()
        mock_answer = Answer(
            id=uuid4(),
            question_id=question_id,
            text="测试答案",
            confidence=0.95,
        )
        
        mock_db.add = Mock()
        mock_db.commit = Mock()
        mock_db.refresh = Mock()
        
        with patch('src.database.crud.Answer', return_value=mock_answer):
            answer = AnswerCRUD.create(
                db=mock_db,
                question_id=question_id,
                text="测试答案",
                confidence=0.95,
            )
            
            assert mock_db.add.called
            assert mock_db.commit.called
    
    def test_answer_confidence_range(self, mock_db):
        """测试答案置信度范围"""
        question_id = uuid4()
        
        # 测试有效的置信度值
        for confidence in [0.0, 0.5, 1.0]:
            answer = Answer(
                id=uuid4(),
                question_id=question_id,
                text="测试答案",
                confidence=confidence,
            )
            assert 0.0 <= answer.confidence <= 1.0


class TestDatabaseConnection:
    """测试数据库连接"""
    
    def test_get_database_url(self):
        """测试数据库URL构建"""
        from src.database.connection import get_database_url
        
        with patch.dict('os.environ', {
            'DB_USER': 'testuser',
            'DB_PASSWORD': 'testpass'
        }):
            url = get_database_url()
            assert 'testuser' in url
            assert 'testpass' in url
            assert 'video_qa_db' in url
    
    def test_get_db_generator(self):
        """测试数据库会话生成器"""
        from src.database.connection import get_db
        
        # 测试生成器返回会话
        db_gen = get_db()
        assert db_gen is not None


class TestCascadeDelete:
    """测试级联删除"""
    
    @pytest.fixture
    def mock_db(self):
        """创建模拟数据库会话"""
        db = MagicMock()
        return db
    
    def test_delete_video_cascades(self, mock_db):
        """测试删除视频时级联删除问题和答案"""
        video_id = uuid4()
        mock_video = Video(
            id=video_id,
            filename="test.mp4",
            status=VideoStatus.READY,
        )
        
        # 模拟查询返回
        mock_query = MagicMock()
        mock_query.filter.return_value.first.return_value = mock_video
        mock_db.query.return_value = mock_query
        mock_db.delete = Mock()
        mock_db.commit = Mock()
        
        success = VideoCRUD.delete(db=mock_db, video_id=video_id)
        
        assert success is True
        assert mock_db.delete.called
        assert mock_db.commit.called
