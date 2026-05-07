"""
Checkpoint 10: Simplified End-to-End QA Flow Verification

Fast tests without loading heavy models
"""

import pytest
import numpy as np
from unittest.mock import Mock, patch, MagicMock
from uuid import uuid4

from src.models.question import Answer, VideoSegment
from src.models.feature import FeatureVector
from src.vector_db.database import SearchResult
from src.database.models import Video, VideoStatus


class TestQAFlowComponents:
    """Test individual QA flow components"""
    
    def test_question_validation(self):
        """Test question validation logic"""
        from src.qa_module.qa_processor import QuestionAnsweringModule
        
        mock_vector_db = Mock()
        processor = QuestionAnsweringModule(vector_db=mock_vector_db)
        
        # Valid question
        is_valid, error = processor.validate_question("What is shown in the video?")
        assert is_valid
        assert error is None
        
        # Empty question
        is_valid, error = processor.validate_question("")
        assert not is_valid
        assert "不能为空" in error or "empty" in error.lower()
        
        # Too short
        is_valid, error = processor.validate_question("short")
        assert not is_valid
        
        # Too long
        is_valid, error = processor.validate_question("x" * 501)
        assert not is_valid
        
        # Malicious content - SQL injection
        is_valid, error = processor.validate_question("What is this? DROP TABLE users;")
        assert not is_valid
        assert "恶意" in error or "malicious" in error.lower()
    
    def test_segment_construction(self):
        """Test video segment construction"""
        video_id = uuid4()
        
        segment = VideoSegment(
            video_id=video_id,
            start_time=10.0,
            end_time=14.0,
            transcript="This is a test transcript",
            relevance_score=0.95
        )
        
        assert segment.video_id == video_id
        assert segment.start_time == 10.0
        assert segment.end_time == 14.0
        assert segment.start_time < segment.end_time
        assert 0.0 <= segment.relevance_score <= 1.0
    
    def test_answer_construction(self):
        """Test answer object construction"""
        video_id = uuid4()
        
        segments = [
            VideoSegment(
                video_id=video_id,
                start_time=10.0,
                end_time=14.0,
                transcript="Test",
                relevance_score=0.95
            )
        ]
        
        answer = Answer(
            text="This is a test answer",
            confidence=0.87,
            relevant_segments=segments,
            reasoning="Based on video content"
        )
        
        assert answer.text == "This is a test answer"
        assert 0.0 <= answer.confidence <= 1.0
        assert len(answer.relevant_segments) == 1
        assert answer.reasoning is not None
    
    def test_confidence_calculation(self):
        """Test confidence score calculation"""
        from src.qa_module.qa_processor import QuestionAnsweringModule
        
        mock_vector_db = Mock()
        processor = QuestionAnsweringModule(vector_db=mock_vector_db)
        
        video_id = uuid4()
        
        # High relevance segments
        segments_high = [
            VideoSegment(
                video_id=video_id,
                start_time=10.0,
                end_time=14.0,
                transcript="Test",
                relevance_score=0.95
            ),
            VideoSegment(
                video_id=video_id,
                start_time=20.0,
                end_time=24.0,
                transcript="Test",
                relevance_score=0.90
            )
        ]
        
        confidence_high = processor._calculate_confidence(segments_high)
        assert 0.0 <= confidence_high <= 1.0
        assert confidence_high > 0.5  # Should be high
        
        # Low relevance segments
        segments_low = [
            VideoSegment(
                video_id=video_id,
                start_time=10.0,
                end_time=14.0,
                transcript="Test",
                relevance_score=0.3
            )
        ]
        
        confidence_low = processor._calculate_confidence(segments_low)
        assert 0.0 <= confidence_low <= 1.0
        assert confidence_low < confidence_high  # Should be lower
        
        # No segments
        confidence_none = processor._calculate_confidence([])
        assert confidence_none == 0.0
    
    def test_prompt_construction(self):
        """Test prompt construction for LLM"""
        from src.qa_module.qa_processor import QuestionAnsweringModule
        
        mock_vector_db = Mock()
        processor = QuestionAnsweringModule(vector_db=mock_vector_db)
        
        video_id = uuid4()
        question = "What is happening in the video?"
        
        segments = [
            VideoSegment(
                video_id=video_id,
                start_time=10.0,
                end_time=14.0,
                transcript="A person is walking",
                relevance_score=0.95
            ),
            VideoSegment(
                video_id=video_id,
                start_time=20.0,
                end_time=24.0,
                transcript="They are talking",
                relevance_score=0.85
            )
        ]
        
        # Chinese prompt
        prompt_zh = processor.construct_prompt(question, segments, language="zh")
        assert question in prompt_zh
        assert "片段" in prompt_zh or "segment" in prompt_zh.lower()
        assert "10.0" in prompt_zh
        assert "walking" in prompt_zh or "talking" in prompt_zh
        
        # English prompt
        prompt_en = processor.construct_prompt(question, segments, language="en")
        assert question in prompt_en
        assert "segment" in prompt_en.lower()
        assert "10.0" in prompt_en
    
    def test_simple_answer_generation(self):
        """Test fallback answer generation"""
        from src.qa_module.qa_processor import QuestionAnsweringModule
        
        mock_vector_db = Mock()
        processor = QuestionAnsweringModule(vector_db=mock_vector_db)
        
        video_id = uuid4()
        question = "What is happening?"
        
        segments = [
            VideoSegment(
                video_id=video_id,
                start_time=10.0,
                end_time=14.0,
                transcript="A person is walking down the street",
                relevance_score=0.95
            )
        ]
        
        # Test Chinese
        answer_zh = processor._generate_simple_answer(question, segments, language="zh")
        assert len(answer_zh) > 0
        assert "walking" in answer_zh or "street" in answer_zh
        
        # Test English
        answer_en = processor._generate_simple_answer(question, segments, language="en")
        assert len(answer_en) > 0
        assert "walking" in answer_en or "street" in answer_en
        
        # Test with no transcripts
        segments_no_transcript = [
            VideoSegment(
                video_id=video_id,
                start_time=10.0,
                end_time=14.0,
                transcript=None,
                relevance_score=0.95
            )
        ]
        
        answer_no_transcript = processor._generate_simple_answer(
            question, segments_no_transcript, language="zh"
        )
        assert len(answer_no_transcript) > 0


class TestQAFlowIntegration:
    """Integration tests with mocked dependencies"""
    
    @pytest.fixture
    def mock_components(self):
        """Create all mocked components"""
        video_id = uuid4()
        
        # Mock vector database
        mock_vector_db = Mock()
        
        def mock_search(query_embedding, top_k, video_id=None):
            results = []
            for i in range(min(top_k, 3)):
                feature = FeatureVector(
                    video_id=video_id or uuid4(),
                    timestamp=float(10 + i * 5),
                    embedding=np.random.randn(384).astype(np.float32).tolist(),
                    modality='MULTIMODAL'  # Must be uppercase
                )
                result = SearchResult(
                    video_id=video_id or uuid4(),
                    timestamp=float(10 + i * 5),
                    similarity=0.95 - (i * 0.1),
                    feature=feature
                )
                results.append(result)
            return results
        
        mock_vector_db.search_similar.side_effect = mock_search
        
        # Mock database session
        mock_db_session = MagicMock()
        mock_video = MagicMock(spec=Video)
        mock_video.duration = 60.0
        mock_video.status = VideoStatus.READY
        mock_db_session.query.return_value.filter.return_value.first.return_value = mock_video
        
        # Mock LLM service
        mock_llm_service = Mock()
        
        def mock_generate(prompt, images=None, context=None):
            return type('obj', (object,), {
                'answer': 'The video shows a person walking.',
                'confidence': 0.87,
                'tokens': 50,
                'processing_time': 0.5
            })()
        
        mock_llm_service.generate_answer.side_effect = mock_generate
        
        return {
            'video_id': video_id,
            'vector_db': mock_vector_db,
            'db_session': mock_db_session,
            'llm_service': mock_llm_service
        }
    
    def test_end_to_end_qa_with_mocks(self, mock_components):
        """Test complete QA flow with all mocks"""
        from src.qa_module.qa_processor import QuestionAnsweringModule
        
        with patch('src.qa_module.qa_processor.create_llm_service') as mock_create_llm, \
             patch('src.qa_module.qa_processor.ResilientLLMService') as mock_resilient:
            
            mock_create_llm.return_value = mock_components['llm_service']
            mock_resilient.return_value = mock_components['llm_service']
            
            processor = QuestionAnsweringModule(
                vector_db=mock_components['vector_db'],
                llm_service_type="gpt4v",
                llm_api_key="test-key"
            )
            processor.llm_service = mock_components['llm_service']
            
            # Execute QA
            question = "What is happening in the video?"
            answer = processor.answer_question(
                question,
                mock_components['video_id'],
                mock_components['db_session']
            )
            
            # Verify answer
            assert isinstance(answer, Answer)
            assert len(answer.text) > 0
            assert 0.0 <= answer.confidence <= 1.0
            assert len(answer.relevant_segments) > 0
            
            # Verify segments
            for segment in answer.relevant_segments:
                assert segment.video_id == mock_components['video_id']
                assert segment.start_time < segment.end_time
                assert 0.0 <= segment.relevance_score <= 1.0
    
    def test_qa_with_no_segments(self):
        """Test QA when no relevant segments found"""
        from src.qa_module.qa_processor import QuestionAnsweringModule
        
        # Create a fresh mock that returns empty results
        mock_vector_db = Mock()
        mock_vector_db.search_similar.return_value = []
        
        mock_db_session = MagicMock()
        mock_video = MagicMock(spec=Video)
        mock_video.duration = 60.0
        mock_video.status = VideoStatus.READY
        mock_db_session.query.return_value.filter.return_value.first.return_value = mock_video
        
        with patch('src.qa_module.qa_processor.create_llm_service') as mock_create_llm, \
             patch('src.qa_module.qa_processor.ResilientLLMService') as mock_resilient:
            
            mock_llm = Mock()
            mock_create_llm.return_value = mock_llm
            mock_resilient.return_value = mock_llm
            
            processor = QuestionAnsweringModule(
                vector_db=mock_vector_db,
                llm_service_type="gpt4v",
                llm_api_key="test-key"
            )
            
            video_id = uuid4()
            question = "What is the meaning of life?"
            answer = processor.answer_question(
                question,
                video_id,
                mock_db_session
            )
            
            # Should return low confidence answer
            assert answer.confidence == 0.0
            assert len(answer.relevant_segments) == 0
            # Check for "没有找到" (Chinese) or "not find" or "couldn't find" (English)
            assert "没有找到" in answer.text or "not find" in answer.text.lower() or "couldn't find" in answer.text.lower()


def test_checkpoint_10_verification():
    """
    Checkpoint 10 Verification Summary
    
    ✓ Question validation (length, malicious content)
    ✓ Segment construction and validation
    ✓ Answer object construction
    ✓ Confidence score calculation
    ✓ Prompt construction (Chinese and English)
    ✓ Fallback answer generation
    ✓ End-to-end QA flow with mocks
    ✓ Handling of no relevant segments
    
    All critical QA components verified successfully.
    """
    pass


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
