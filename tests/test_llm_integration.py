"""
集成测试：多模态LLM服务与QA处理器集成

测试任务 9 的集成
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest

from src.llm_service import LLMResponse, ResilientLLMService
from src.models.question import VideoSegment
from src.qa_module.qa_processor import QuestionAnsweringModule
from src.vector_db.database import VectorDatabase


class TestLLMIntegration:
    """测试LLM服务与QA处理器的集成"""

    @patch("openai.OpenAI")
    def test_qa_processor_with_llm_service(self, mock_openai):
        """测试QA处理器使用LLM服务生成答案"""
        # Mock OpenAI client
        mock_client = MagicMock()
        mock_openai.return_value = mock_client

        # Mock LLM response
        mock_response = MagicMock()
        mock_response.choices = [
            MagicMock(
                message=MagicMock(content="The video shows a cat playing with a ball."),
                finish_reason="stop",
            )
        ]
        mock_response.usage = MagicMock(total_tokens=50)
        mock_client.chat.completions.create.return_value = mock_response

        # Create mock vector database
        mock_vector_db = MagicMock(spec=VectorDatabase)

        # Initialize QA processor with LLM service
        qa_processor = QuestionAnsweringModule(
            vector_db=mock_vector_db,
            llm_service_type="gpt4v",
            llm_api_key="test-key",
            llm_max_retries=2,
        )

        # Verify LLM service is initialized
        assert qa_processor.llm_service is not None
        assert isinstance(qa_processor.llm_service, ResilientLLMService)

        # Create test segments with valid UUID
        test_video_id = uuid.uuid4()
        segments = [
            VideoSegment(
                video_id=test_video_id,
                start_time=10.0,
                end_time=15.0,
                frames=[],
                transcript="A cat is playing with a ball",
                relevance_score=0.95,
            )
        ]

        # Generate answer
        answer = qa_processor.generate_answer(
            question="What is happening in the video?",
            segments=segments,
            language="en",
        )

        # Verify answer
        assert answer.text == "The video shows a cat playing with a ball."
        assert answer.confidence > 0
        assert len(answer.relevant_segments) == 1

    def test_qa_processor_without_llm_service(self):
        """测试QA处理器在没有LLM服务时使用降级策略"""
        # Create mock vector database
        mock_vector_db = MagicMock(spec=VectorDatabase)

        # Initialize QA processor without LLM service (invalid API key)
        qa_processor = QuestionAnsweringModule(
            vector_db=mock_vector_db,
            llm_service_type="gpt4v",
            llm_api_key=None,  # This will cause initialization to fail
        )

        # Verify LLM service is None (fallback mode)
        assert qa_processor.llm_service is None

        # Create test segments with valid UUID
        test_video_id = uuid.uuid4()
        segments = [
            VideoSegment(
                video_id=test_video_id,
                start_time=10.0,
                end_time=15.0,
                frames=[],
                transcript="A cat is playing with a ball",
                relevance_score=0.95,
            )
        ]

        # Generate answer (should use fallback)
        answer = qa_processor.generate_answer(
            question="What is happening in the video?",
            segments=segments,
            language="en",
        )

        # Verify fallback answer
        assert answer.text is not None
        assert answer.confidence > 0
        assert len(answer.relevant_segments) == 1

    @patch("openai.OpenAI")
    def test_qa_processor_llm_retry_on_failure(self, mock_openai):
        """测试LLM服务失败时的重试机制"""
        # Mock OpenAI client
        mock_client = MagicMock()
        mock_openai.return_value = mock_client

        # First call fails, second call succeeds
        mock_response = MagicMock()
        mock_response.choices = [
            MagicMock(
                message=MagicMock(content="Success after retry"),
                finish_reason="stop",
            )
        ]
        mock_response.usage = MagicMock(total_tokens=50)

        mock_client.chat.completions.create.side_effect = [
            Exception("API Error"),
            mock_response,
        ]

        # Create mock vector database
        mock_vector_db = MagicMock(spec=VectorDatabase)

        # Initialize QA processor with LLM service
        qa_processor = QuestionAnsweringModule(
            vector_db=mock_vector_db,
            llm_service_type="gpt4v",
            llm_api_key="test-key",
            llm_max_retries=2,
        )

        # Create test segments with valid UUID
        test_video_id = uuid.uuid4()
        segments = [
            VideoSegment(
                video_id=test_video_id,
                start_time=10.0,
                end_time=15.0,
                frames=[],
                transcript="Test content",
                relevance_score=0.9,
            )
        ]

        # Generate answer (should succeed after retry)
        answer = qa_processor.generate_answer(
            question="Test question?",
            segments=segments,
        )

        # Verify answer
        assert answer.text == "Success after retry"
        assert mock_client.chat.completions.create.call_count == 2

    @patch("openai.OpenAI")
    def test_qa_processor_llm_fallback_after_all_retries_fail(self, mock_openai):
        """测试所有重试失败后的降级策略"""
        # Mock OpenAI client
        mock_client = MagicMock()
        mock_openai.return_value = mock_client

        # All calls fail
        mock_client.chat.completions.create.side_effect = Exception("Persistent API Error")

        # Create mock vector database
        mock_vector_db = MagicMock(spec=VectorDatabase)

        # Initialize QA processor with LLM service
        qa_processor = QuestionAnsweringModule(
            vector_db=mock_vector_db,
            llm_service_type="gpt4v",
            llm_api_key="test-key",
            llm_max_retries=2,
            llm_enable_fallback=True,
        )

        # Create test segments with valid UUID
        test_video_id = uuid.uuid4()
        segments = [
            VideoSegment(
                video_id=test_video_id,
                start_time=10.0,
                end_time=15.0,
                frames=[],
                transcript="Test content",
                relevance_score=0.9,
            )
        ]

        # Generate answer (should use fallback)
        answer = qa_processor.generate_answer(
            question="Test question?",
            segments=segments,
        )

        # Verify fallback answer
        assert "服务暂时不可用" in answer.text or "Test content" in answer.text
        assert answer.confidence <= 0.5  # Fallback has lower confidence

    def test_qa_processor_no_segments(self):
        """测试没有相关片段时的处理"""
        # Create mock vector database
        mock_vector_db = MagicMock(spec=VectorDatabase)

        # Initialize QA processor
        qa_processor = QuestionAnsweringModule(
            vector_db=mock_vector_db,
            llm_service_type="gpt4v",
            llm_api_key=None,  # No LLM service
        )

        # Generate answer with no segments
        answer = qa_processor.generate_answer(
            question="Test question?",
            segments=[],
            language="zh",
        )

        # Verify default answer
        assert "没有找到" in answer.text or "未找到" in answer.text
        assert answer.confidence == 0.0
        assert len(answer.relevant_segments) == 0
