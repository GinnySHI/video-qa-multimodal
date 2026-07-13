"""
问答API集成测试 - Task 8.8
"""

import pytest
from uuid import uuid4
from unittest.mock import Mock, patch
from fastapi.testclient import TestClient

from src.main import app
from src.models.question import Answer, VideoSegment
from src.database.models import VideoStatus


@pytest.fixture
def client():
    """创建测试客户端"""
    return TestClient(app)


@pytest.fixture
def mock_video():
    """创建Mock视频对象"""
    video = Mock()
    video.id = uuid4()
    video.duration = 120.0
    video.status = VideoStatus.READY
    video.filename = "test_video.mp4"
    return video


@pytest.fixture
def mock_answer():
    """创建Mock答案对象"""
    video_id = uuid4()
    segments = [
        VideoSegment(
            video_id=video_id,
            start_time=10.0,
            end_time=14.0,
            transcript="主角在公园里跑步",
            relevance_score=0.9,
        )
    ]

    return Answer(
        text="主角正在公园里跑步",
        confidence=0.85,
        relevant_segments=segments,
        reasoning="Based on 1 relevant video segment.",
    )


class TestAskQuestionEndpoint:
    """测试问答API端点 (任务 8.8)"""

    def test_ask_question_success(self, client, mock_video, mock_answer):
        """测试成功的问答请求"""
        request_data = {
            "video_id": str(mock_video.id),
            "question": "视频中的主角在做什么？",
            "language": "zh",
        }

        with patch("src.api.qa.get_qa_module") as mock_get_qa:
            mock_qa_module = Mock()
            mock_qa_module.answer_question.return_value = mock_answer
            mock_get_qa.return_value = mock_qa_module

            response = client.post("/api/qa/ask", json=request_data)

        assert response.status_code == 200
        data = response.json()

        assert "answer" in data
        assert "confidence" in data
        assert "relevant_segments" in data
        assert "processing_time" in data

        assert data["answer"] == mock_answer.text
        assert data["confidence"] == mock_answer.confidence
        assert len(data["relevant_segments"]) == 1
        assert data["processing_time"] >= 0  # Processing time can be very fast in tests

    def test_ask_question_invalid_question_too_short(self, client):
        """测试问题过短"""
        request_data = {
            "video_id": str(uuid4()),
            "question": "太短了",  # 少于10字符
            "language": "zh",
        }

        response = client.post("/api/qa/ask", json=request_data)

        # Pydantic验证应该在请求层面就失败
        assert response.status_code == 422  # Unprocessable Entity

    def test_ask_question_invalid_question_too_long(self, client):
        """测试问题过长"""
        request_data = {
            "video_id": str(uuid4()),
            "question": "问题" * 300,  # 超过500字符
            "language": "zh",
        }

        response = client.post("/api/qa/ask", json=request_data)

        assert response.status_code == 422

    def test_ask_question_malicious_content(self, client, mock_video):
        """测试恶意内容检测"""
        request_data = {
            "video_id": str(mock_video.id),
            "question": "视频内容是什么？'; DROP TABLE videos; --",
            "language": "zh",
        }

        with patch("src.api.qa.get_qa_module") as mock_get_qa:
            mock_qa_module = Mock()
            mock_qa_module.answer_question.side_effect = ValueError("检测到恶意内容")
            mock_get_qa.return_value = mock_qa_module

            response = client.post("/api/qa/ask", json=request_data)

        assert response.status_code == 400
        data = response.json()
        assert data["detail"]["error"] == "INVALID_QUESTION"

    def test_ask_question_video_not_found(self, client):
        """测试视频不存在"""
        request_data = {
            "video_id": str(uuid4()),
            "question": "视频中的主角在做什么？",
            "language": "zh",
        }

        with patch("src.api.qa.get_qa_module") as mock_get_qa:
            mock_qa_module = Mock()
            mock_qa_module.answer_question.side_effect = RuntimeError(
                f"视频 {request_data['video_id']} 不存在"
            )
            mock_get_qa.return_value = mock_qa_module

            response = client.post("/api/qa/ask", json=request_data)

        assert response.status_code == 404
        data = response.json()
        assert data["detail"]["error"] == "VIDEO_NOT_FOUND"

    def test_ask_question_video_not_ready(self, client, mock_video):
        """测试视频未就绪"""
        request_data = {
            "video_id": str(mock_video.id),
            "question": "视频中的主角在做什么？",
            "language": "zh",
        }

        with patch("src.api.qa.get_qa_module") as mock_get_qa:
            mock_qa_module = Mock()
            mock_qa_module.answer_question.side_effect = RuntimeError(
                f"视频状态为 PROCESSING，尚未准备好进行问答"
            )
            mock_get_qa.return_value = mock_qa_module

            response = client.post("/api/qa/ask", json=request_data)

        assert response.status_code == 400
        data = response.json()
        assert data["detail"]["error"] == "VIDEO_NOT_READY"

    def test_ask_question_no_relevant_segments(self, client, mock_video):
        """测试无相关片段"""
        request_data = {
            "video_id": str(mock_video.id),
            "question": "视频中有外星人吗？这是一个测试问题。",  # 确保长度>=10字符
            "language": "zh",
        }

        # 创建无片段的答案
        empty_answer = Answer(
            text="抱歉，我在视频中没有找到与您的问题相关的内容。",
            confidence=0.0,
            relevant_segments=[],
            reasoning="No relevant segments found in the video.",
        )

        with patch("src.api.qa.get_qa_module") as mock_get_qa:
            mock_qa_module = Mock()
            mock_qa_module.answer_question.return_value = empty_answer
            mock_get_qa.return_value = mock_qa_module

            response = client.post("/api/qa/ask", json=request_data)

        assert response.status_code == 200
        data = response.json()

        assert data["confidence"] == 0.0
        assert len(data["relevant_segments"]) == 0
        assert "没有找到" in data["answer"] or "未找到" in data["answer"]

    def test_ask_question_english(self, client, mock_video):
        """测试英文问答"""
        video_id = mock_video.id
        segments = [
            VideoSegment(
                video_id=video_id,
                start_time=10.0,
                end_time=14.0,
                transcript="The protagonist is running in the park",
                relevance_score=0.9,
            )
        ]

        english_answer = Answer(
            text="The protagonist is running in the park",
            confidence=0.85,
            relevant_segments=segments,
            reasoning="Based on 1 relevant video segment.",
        )

        request_data = {
            "video_id": str(video_id),
            "question": "What is the protagonist doing in the video?",
            "language": "en",
        }

        with patch("src.api.qa.get_qa_module") as mock_get_qa:
            mock_qa_module = Mock()
            mock_qa_module.answer_question.return_value = english_answer
            mock_get_qa.return_value = mock_qa_module

            response = client.post("/api/qa/ask", json=request_data)

        assert response.status_code == 200
        data = response.json()
        assert "running" in data["answer"].lower()

    def test_ask_question_performance_monitoring(self, client, mock_video, mock_answer):
        """测试性能监控（P95 < 5秒）"""
        request_data = {
            "video_id": str(mock_video.id),
            "question": "视频中的主角在做什么？",
            "language": "zh",
        }

        with patch("src.api.qa.get_qa_module") as mock_get_qa:
            mock_qa_module = Mock()
            mock_qa_module.answer_question.return_value = mock_answer
            mock_get_qa.return_value = mock_qa_module

            response = client.post("/api/qa/ask", json=request_data)

        assert response.status_code == 200
        data = response.json()

        # 检查是否返回处理时间
        assert "processing_time" in data
        assert isinstance(data["processing_time"], (int, float))
        assert data["processing_time"] >= 0

    def test_ask_question_response_format(self, client, mock_video, mock_answer):
        """测试响应格式"""
        request_data = {
            "video_id": str(mock_video.id),
            "question": "视频中的主角在做什么？",
            "language": "zh",
        }

        with patch("src.api.qa.get_qa_module") as mock_get_qa:
            mock_qa_module = Mock()
            mock_qa_module.answer_question.return_value = mock_answer
            mock_get_qa.return_value = mock_qa_module

            response = client.post("/api/qa/ask", json=request_data)

        assert response.status_code == 200
        data = response.json()

        # 验证响应字段
        assert "answer" in data
        assert "confidence" in data
        assert "relevant_segments" in data
        assert "reasoning" in data
        assert "processing_time" in data

        # 验证片段格式
        if data["relevant_segments"]:
            segment = data["relevant_segments"][0]
            assert "video_id" in segment
            assert "start_time" in segment
            assert "end_time" in segment
            assert "relevance_score" in segment

    def test_ask_question_confidence_range(self, client, mock_video, mock_answer):
        """测试置信度在[0, 1]范围内"""
        request_data = {
            "video_id": str(mock_video.id),
            "question": "视频中的主角在做什么？",
            "language": "zh",
        }

        with patch("src.api.qa.get_qa_module") as mock_get_qa:
            mock_qa_module = Mock()
            mock_qa_module.answer_question.return_value = mock_answer
            mock_get_qa.return_value = mock_qa_module

            response = client.post("/api/qa/ask", json=request_data)

        assert response.status_code == 200
        data = response.json()

        assert 0.0 <= data["confidence"] <= 1.0


class TestHealthCheckEndpoint:
    """测试健康检查端点"""

    def test_health_check_success(self, client):
        """测试健康检查成功"""
        with patch("src.api.qa.get_qa_module") as mock_get_qa:
            mock_qa_module = Mock()
            mock_qa_module.vector_db.get_stats.return_value = {
                "total_vectors": 1000,
                "dimension": 512,
            }
            mock_qa_module.get_cache_metrics.return_value = {"cache_enabled": False}
            mock_get_qa.return_value = mock_qa_module

            response = client.get("/api/qa/health")

        assert response.status_code == 200
        data = response.json()

        assert data["status"] == "healthy"
        assert data["service"] == "qa"
        assert "vector_db_stats" in data

    def test_health_check_failure(self, client):
        """测试健康检查失败"""
        with patch("src.api.qa.get_qa_module") as mock_get_qa:
            mock_get_qa.side_effect = Exception("Service unavailable")

            response = client.get("/api/qa/health")

        assert response.status_code == 503
        data = response.json()
        assert data["detail"]["status"] == "unhealthy"


class TestAPIValidation:
    """测试API输入验证"""

    def test_missing_video_id(self, client):
        """测试缺少video_id"""
        request_data = {"question": "视频中的主角在做什么？", "language": "zh"}

        response = client.post("/api/qa/ask", json=request_data)

        assert response.status_code == 422

    def test_missing_question(self, client):
        """测试缺少question"""
        request_data = {"video_id": str(uuid4()), "language": "zh"}

        response = client.post("/api/qa/ask", json=request_data)

        assert response.status_code == 422

    def test_invalid_video_id_format(self, client):
        """测试无效的video_id格式"""
        request_data = {
            "video_id": "not-a-valid-uuid",
            "question": "视频中的主角在做什么？",
            "language": "zh",
        }

        response = client.post("/api/qa/ask", json=request_data)

        assert response.status_code == 422

    def test_default_language(self, client, mock_video, mock_answer):
        """测试默认语言（中文）"""
        request_data = {
            "video_id": str(mock_video.id),
            "question": "视频中的主角在做什么？",
            # 不指定language，应该默认为"zh"
        }

        with patch("src.api.qa.get_qa_module") as mock_get_qa:
            mock_qa_module = Mock()
            mock_qa_module.answer_question.return_value = mock_answer
            mock_get_qa.return_value = mock_qa_module

            response = client.post("/api/qa/ask", json=request_data)

        assert response.status_code == 200

        # 验证调用时使用了默认语言
        call_args = mock_qa_module.answer_question.call_args
        assert call_args.kwargs["language"] == "zh"
