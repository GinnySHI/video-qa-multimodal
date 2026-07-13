"""
QA模块缓存集成测试 - Task 11
"""

from uuid import uuid4
from unittest.mock import Mock, MagicMock, patch

import pytest
import torch

from src.cache.redis_cache import RedisCache
from src.qa_module.qa_processor import QuestionAnsweringModule
from src.models.question import Answer, VideoSegment
from src.database.models import VideoStatus


@pytest.fixture(autouse=True)
def mock_clip_question_encoder():
    model = MagicMock()
    model.to.return_value = model
    model.get_text_features.return_value = torch.ones((1, 512), dtype=torch.float32)
    processor = MagicMock()
    processor.return_value = {"input_ids": torch.ones((1, 4), dtype=torch.long)}
    with patch(
        "src.qa_module.qa_processor.CLIPModel.from_pretrained", return_value=model
    ), patch(
        "src.qa_module.qa_processor.CLIPProcessor.from_pretrained", return_value=processor
    ):
        yield


@pytest.fixture
def mock_vector_db():
    """模拟向量数据库"""
    db = Mock()
    db.search_similar.return_value = []
    return db


@pytest.fixture
def mock_cache():
    """模拟Redis缓存"""
    cache = Mock(spec=RedisCache)
    cache.get_answer.return_value = None
    cache.set_answer.return_value = True
    cache.invalidate_video_cache.return_value = 0
    cache.get_metrics.return_value = {
        "total_requests": 0,
        "cache_hits": 0,
        "cache_misses": 0,
        "hit_rate": 0.0,
    }
    return cache


@pytest.fixture
def mock_db_session():
    """模拟数据库会话"""
    session = Mock()
    return session


@pytest.fixture
def qa_module_with_cache(mock_vector_db, mock_cache):
    """创建带缓存的QA模块"""
    qa_module = QuestionAnsweringModule(
        vector_db=mock_vector_db,
        cache=mock_cache,
        enable_cache=True,
    )
    qa_module.llm_service = None  # 禁用LLM服务
    return qa_module


class TestQACacheIntegration:
    """QA模块缓存集成测试"""
    
    def test_answer_question_cache_miss_then_cache(
        self, qa_module_with_cache, mock_cache, mock_db_session
    ):
        """测试缓存未命中后缓存答案 - 需求 19.1, 19.2"""
        video_id = uuid4()
        question = "视频中的主角在做什么？"
        
        # 模拟视频存在且状态为READY
        mock_video = Mock()
        mock_video.id = video_id
        mock_video.status = VideoStatus.READY
        mock_video.duration = 60.0
        qa_module_with_cache.retrieve_relevant_segments = Mock(
            return_value=[
                VideoSegment(
                    video_id=video_id,
                    start_time=10.0,
                    end_time=14.0,
                    transcript="主角正在公园里跑步",
                    relevance_score=0.9,
                )
            ]
        )
        
        with patch('src.qa_module.qa_processor.VideoCRUD.get_by_id', return_value=mock_video):
            # 模拟缓存未命中
            mock_cache.get_answer.return_value = None
            
            # 调用answer_question
            answer = qa_module_with_cache.answer_question(
                question=question,
                video_id=video_id,
                db_session=mock_db_session,
            )
            
            # 验证调用了get_answer
            mock_cache.get_answer.assert_called_once_with(video_id, question)
            
            # 验证调用了set_answer
            mock_cache.set_answer.assert_called_once()
            call_args = mock_cache.set_answer.call_args
            assert call_args[0][0] == video_id
            assert call_args[0][1] == question
            assert "text" in call_args[0][2]
            assert "confidence" in call_args[0][2]
    
    def test_answer_question_cache_hit(
        self, qa_module_with_cache, mock_cache, mock_db_session
    ):
        """测试缓存命中直接返回 - 需求 19.1"""
        video_id = uuid4()
        question = "视频中的主角在做什么？"
        
        # 模拟视频存在且状态为READY
        mock_video = Mock()
        mock_video.id = video_id
        mock_video.status = VideoStatus.READY
        
        # 模拟缓存命中
        cached_answer = {
            "text": "主角正在公园里跑步",
            "confidence": 0.85,
            "relevant_segments": [
                {
                    "video_id": str(video_id),
                    "start_time": 10.0,
                    "end_time": 14.0,
                    "transcript": "主角在公园里跑步",
                    "relevance_score": 0.9,
                }
            ],
            "reasoning": "Based on 1 segment",
        }
        mock_cache.get_answer.return_value = cached_answer
        
        with patch('src.qa_module.qa_processor.VideoCRUD.get_by_id', return_value=mock_video):
            # 调用answer_question
            answer = qa_module_with_cache.answer_question(
                question=question,
                video_id=video_id,
                db_session=mock_db_session,
            )
            
            # 验证返回了缓存的答案
            assert answer.text == "主角正在公园里跑步"
            assert answer.confidence == 0.85
            assert len(answer.relevant_segments) == 1
            assert "(from cache)" in answer.reasoning
            
            # 验证没有调用set_answer（因为是缓存命中）
            mock_cache.set_answer.assert_not_called()
    
    def test_cache_disabled(self, mock_vector_db, mock_db_session):
        """测试禁用缓存"""
        qa_module = QuestionAnsweringModule(
            vector_db=mock_vector_db,
            cache=None,
            enable_cache=False,
        )
        qa_module.llm_service = None

        video_id = uuid4()
        question = "这是一个用于测试缓存禁用的问题"

        mock_video = Mock()
        mock_video.id = video_id
        mock_video.status = VideoStatus.READY
        mock_video.duration = 60.0

        with patch('src.qa_module.qa_processor.VideoCRUD.get_by_id', return_value=mock_video):
            answer = qa_module.answer_question(
                question=question,
                video_id=video_id,
                db_session=mock_db_session,
            )
            assert answer is not None
    
    def test_invalidate_video_cache(self, qa_module_with_cache, mock_cache):
        """测试清除视频缓存 - 需求 19.3"""
        video_id = uuid4()
        
        # 模拟清除了3个缓存条目
        mock_cache.invalidate_video_cache.return_value = 3
        
        # 调用invalidate_video_cache
        deleted_count = qa_module_with_cache.invalidate_video_cache(video_id)
        
        # 验证调用了cache.invalidate_video_cache
        mock_cache.invalidate_video_cache.assert_called_once_with(video_id)
        assert deleted_count == 3
    
    def test_invalidate_video_cache_disabled(self, mock_vector_db):
        """测试禁用缓存时的清除操作"""
        qa_module = QuestionAnsweringModule(
            vector_db=mock_vector_db,
            cache=None,
            enable_cache=False,
        )
        deleted_count = qa_module.invalidate_video_cache(uuid4())
        assert deleted_count == 0
    
    def test_get_cache_metrics(self, qa_module_with_cache, mock_cache):
        """测试获取缓存指标 - 需求 19.4"""
        # 模拟指标
        mock_cache.get_metrics.return_value = {
            "total_requests": 100,
            "cache_hits": 35,
            "cache_misses": 65,
            "hit_rate": 0.35,
        }
        
        # 获取指标
        metrics = qa_module_with_cache.get_cache_metrics()
        
        # 验证指标
        assert metrics["cache_enabled"] is True
        assert metrics["total_requests"] == 100
        assert metrics["cache_hits"] == 35
        assert metrics["hit_rate"] == 0.35
    
    def test_get_cache_metrics_disabled(self, mock_vector_db):
        """测试禁用缓存时的指标"""
        qa_module = QuestionAnsweringModule(
            vector_db=mock_vector_db,
            cache=None,
            enable_cache=False,
        )
        metrics = qa_module.get_cache_metrics()
        assert metrics["cache_enabled"] is False
    
    def test_cache_failure_does_not_break_qa(
        self, qa_module_with_cache, mock_cache, mock_db_session
    ):
        """测试缓存失败不影响QA功能"""
        video_id = uuid4()
        question = "这是一个用于测试缓存故障的问题"
        
        # 模拟视频
        mock_video = Mock()
        mock_video.id = video_id
        mock_video.status = VideoStatus.READY
        mock_video.duration = 60.0
        qa_module_with_cache.retrieve_relevant_segments = Mock(
            return_value=[
                VideoSegment(
                    video_id=video_id,
                    start_time=5.0,
                    end_time=9.0,
                    transcript="可用于生成答案的测试字幕",
                    relevance_score=0.8,
                )
            ]
        )
        
        # 模拟缓存操作失败
        mock_cache.get_answer.side_effect = Exception("Redis connection failed")
        mock_cache.set_answer.side_effect = Exception("Redis connection failed")
        
        with patch('src.qa_module.qa_processor.VideoCRUD.get_by_id', return_value=mock_video):
            # 调用answer_question应该仍然成功
            answer = qa_module_with_cache.answer_question(
                question=question,
                video_id=video_id,
                db_session=mock_db_session,
            )
            
            # 验证返回了答案
            assert answer is not None
            assert answer.text is not None
    
    def test_cache_with_multiple_questions_same_video(
        self, qa_module_with_cache, mock_cache, mock_db_session
    ):
        """测试同一视频的多个问题缓存"""
        video_id = uuid4()
        questions = [
            "视频中的主角在做什么？",
            "视频的背景音乐是什么？",
            "这个视频具体是在哪里拍摄的？",
        ]
        
        # 模拟视频
        mock_video = Mock()
        mock_video.id = video_id
        mock_video.status = VideoStatus.READY
        mock_video.duration = 60.0
        qa_module_with_cache.retrieve_relevant_segments = Mock(
            return_value=[
                VideoSegment(
                    video_id=video_id,
                    start_time=5.0,
                    end_time=9.0,
                    transcript="可用于生成答案的测试字幕",
                    relevance_score=0.8,
                )
            ]
        )
        
        with patch('src.qa_module.qa_processor.VideoCRUD.get_by_id', return_value=mock_video):
            # 对每个问题调用answer_question
            for question in questions:
                mock_cache.get_answer.return_value = None
                
                answer = qa_module_with_cache.answer_question(
                    question=question,
                    video_id=video_id,
                    db_session=mock_db_session,
                )
                
                assert answer is not None
            
            # 验证调用了3次set_answer
            assert mock_cache.set_answer.call_count == 3


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
