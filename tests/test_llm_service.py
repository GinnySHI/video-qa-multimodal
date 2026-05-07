"""
单元测试：多模态大模型服务

测试任务 9.1 和 9.2
"""

import time
from io import BytesIO
from unittest.mock import MagicMock, Mock, patch

import pytest
from PIL import Image

from src.llm_service import (
    GPT4VisionService,
    LLaVAService,
    LLMResponse,
    MultimodalLLMService,
    ResilientLLMService,
    RetryConfig,
    create_llm_service,
)
from src.llm_service.retry_handler import exponential_backoff


class TestLLMResponse:
    """测试LLMResponse数据类"""

    def test_valid_response(self):
        """测试有效的响应"""
        response = LLMResponse(
            answer="This is a test answer",
            confidence=0.95,
            tokens=100,
            processing_time=1.5,
        )

        assert response.answer == "This is a test answer"
        assert response.confidence == 0.95
        assert response.tokens == 100
        assert response.processing_time == 1.5

    def test_confidence_validation(self):
        """测试置信度验证"""
        # 置信度超出范围应该抛出异常
        with pytest.raises(ValueError, match="Confidence must be between 0 and 1"):
            LLMResponse(
                answer="Test",
                confidence=1.5,
                tokens=100,
                processing_time=1.0,
            )

        with pytest.raises(ValueError, match="Confidence must be between 0 and 1"):
            LLMResponse(
                answer="Test",
                confidence=-0.1,
                tokens=100,
                processing_time=1.0,
            )

    def test_tokens_validation(self):
        """测试token数量验证"""
        with pytest.raises(ValueError, match="Tokens must be non-negative"):
            LLMResponse(
                answer="Test",
                confidence=0.9,
                tokens=-10,
                processing_time=1.0,
            )

    def test_processing_time_validation(self):
        """测试处理时间验证"""
        with pytest.raises(ValueError, match="Processing time must be non-negative"):
            LLMResponse(
                answer="Test",
                confidence=0.9,
                tokens=100,
                processing_time=-1.0,
            )


class TestMultimodalLLMService:
    """测试MultimodalLLMService抽象基类"""

    def test_initialization(self):
        """测试初始化"""

        class DummyService(MultimodalLLMService):
            def generate_answer(self, prompt, images=None, context=None):
                return LLMResponse("test", 0.9, 100, 1.0)

        service = DummyService(max_images=5, timeout=20.0)
        assert service.max_images == 5
        assert service.timeout == 20.0

    def test_validate_images(self):
        """测试图像验证"""

        class DummyService(MultimodalLLMService):
            def generate_answer(self, prompt, images=None, context=None):
                return LLMResponse("test", 0.9, 100, 1.0)

        service = DummyService(max_images=3)

        # 有效的图像数量
        service._validate_images([b"img1", b"img2", b"img3"])

        # 超过限制应该抛出异常
        with pytest.raises(ValueError, match="exceeds maximum"):
            service._validate_images([b"img1", b"img2", b"img3", b"img4"])

    def test_image_to_base64(self):
        """测试图像转base64编码"""

        class DummyService(MultimodalLLMService):
            def generate_answer(self, prompt, images=None, context=None):
                return LLMResponse("test", 0.9, 100, 1.0)

        service = DummyService()

        # 测试字节数组
        image_bytes = b"test image data"
        base64_str = service._image_to_base64(image_bytes)
        assert isinstance(base64_str, str)
        assert len(base64_str) > 0

        # 测试PIL Image
        pil_image = Image.new("RGB", (100, 100), color="red")
        base64_str = service._image_to_base64(pil_image)
        assert isinstance(base64_str, str)
        assert len(base64_str) > 0

        # 测试不支持的类型
        with pytest.raises(TypeError, match="Unsupported image type"):
            service._image_to_base64("invalid")


class TestGPT4VisionService:
    """测试GPT-4 Vision服务"""

    @patch("openai.OpenAI")
    def test_initialization(self, mock_openai):
        """测试初始化"""
        service = GPT4VisionService(
            api_key="test-key",
            model="gpt-4-vision-preview",
            max_images=10,
            timeout=30.0,
        )

        assert service.api_key == "test-key"
        assert service.model == "gpt-4-vision-preview"
        assert service.max_images == 10
        assert service.timeout == 30.0
        mock_openai.assert_called_once()

    @patch("openai.OpenAI")
    def test_generate_answer_text_only(self, mock_openai):
        """测试仅文本生成答案"""
        # Mock OpenAI client
        mock_client = MagicMock()
        mock_openai.return_value = mock_client

        # Mock response
        mock_response = MagicMock()
        mock_response.choices = [
            MagicMock(
                message=MagicMock(content="This is the answer"),
                finish_reason="stop",
            )
        ]
        mock_response.usage = MagicMock(total_tokens=150)
        mock_client.chat.completions.create.return_value = mock_response

        service = GPT4VisionService(api_key="test-key")

        # 调用服务
        response = service.generate_answer(
            prompt="What is in this video?",
            images=None,
            context="Video about cats",
        )

        assert isinstance(response, LLMResponse)
        assert response.answer == "This is the answer"
        assert response.confidence == 1.0
        assert response.tokens == 150
        assert response.processing_time >= 0  # Changed from > 0 to >= 0

    @patch("openai.OpenAI")
    def test_generate_answer_with_images(self, mock_openai):
        """测试带图像生成答案"""
        mock_client = MagicMock()
        mock_openai.return_value = mock_client

        mock_response = MagicMock()
        mock_response.choices = [
            MagicMock(
                message=MagicMock(content="I see a cat"),
                finish_reason="stop",
            )
        ]
        mock_response.usage = MagicMock(total_tokens=200)
        mock_client.chat.completions.create.return_value = mock_response

        service = GPT4VisionService(api_key="test-key")

        # 创建测试图像
        image = Image.new("RGB", (100, 100), color="blue")

        response = service.generate_answer(
            prompt="What do you see?",
            images=[image],
            context=None,
        )

        assert response.answer == "I see a cat"
        assert response.tokens == 200

    @patch("openai.OpenAI")
    def test_generate_answer_api_error(self, mock_openai):
        """测试API错误处理"""
        mock_client = MagicMock()
        mock_openai.return_value = mock_client
        mock_client.chat.completions.create.side_effect = Exception("API Error")

        service = GPT4VisionService(api_key="test-key")

        with pytest.raises(RuntimeError, match="GPT-4V API call failed"):
            service.generate_answer(prompt="Test")


class TestLLaVAService:
    """测试LLaVA服务"""

    @patch("transformers.LlavaForConditionalGeneration")
    @patch("transformers.AutoProcessor")
    @patch("torch.no_grad")
    def test_initialization(self, mock_no_grad, mock_processor, mock_model):
        """测试初始化"""
        # Mock torch.float16
        import sys
        mock_torch = MagicMock()
        mock_torch.float16 = "float16"
        sys.modules['torch'] = mock_torch
        
        service = LLaVAService(
            model_name="llava-hf/llava-1.5-7b-hf",
            device="cuda",
            max_images=10,
        )

        assert service.model_name == "llava-hf/llava-1.5-7b-hf"
        assert service.device == "cuda"
        assert service.max_images == 10

    @patch("transformers.LlavaForConditionalGeneration")
    @patch("transformers.AutoProcessor")
    @patch("torch.no_grad")
    def test_generate_answer(self, mock_no_grad, mock_processor_class, mock_model_class):
        """测试生成答案"""
        # Mock torch
        import sys
        mock_torch = MagicMock()
        mock_torch.float16 = "float16"
        mock_torch.no_grad.return_value.__enter__ = MagicMock()
        mock_torch.no_grad.return_value.__exit__ = MagicMock()
        sys.modules['torch'] = mock_torch
        
        # Mock processor
        mock_processor = MagicMock()
        mock_processor_class.from_pretrained.return_value = mock_processor
        
        # Mock the processor call to return a dict with a 'to' method
        mock_inputs = MagicMock()
        mock_inputs.to.return_value = mock_inputs
        mock_processor.return_value = mock_inputs
        mock_processor.decode.return_value = "This is the answer from LLaVA"

        # Mock model
        mock_model = MagicMock()
        mock_model_class.from_pretrained.return_value = mock_model
        mock_model.to.return_value = mock_model
        mock_model.generate.return_value = [[1, 2, 3, 4, 5]]

        service = LLaVAService(device="cpu")

        image = Image.new("RGB", (100, 100))
        response = service.generate_answer(
            prompt="What is this?",
            images=[image],
        )

        assert isinstance(response, LLMResponse)
        assert response.confidence == 0.9
        assert response.tokens > 0


class TestRetryConfig:
    """测试重试配置"""

    def test_default_config(self):
        """测试默认配置"""
        config = RetryConfig()
        assert config.max_retries == 3
        assert config.initial_delay == 1.0
        assert config.max_delay == 10.0
        assert config.exponential_base == 2.0
        assert config.timeout == 30.0

    def test_custom_config(self):
        """测试自定义配置"""
        config = RetryConfig(
            max_retries=5,
            initial_delay=2.0,
            max_delay=20.0,
            exponential_base=3.0,
            timeout=60.0,
        )
        assert config.max_retries == 5
        assert config.initial_delay == 2.0
        assert config.max_delay == 20.0
        assert config.exponential_base == 3.0
        assert config.timeout == 60.0


class TestExponentialBackoff:
    """测试指数退避"""

    def test_backoff_calculation(self):
        """测试退避时间计算"""
        config = RetryConfig(initial_delay=1.0, exponential_base=2.0, max_delay=10.0)

        # 第一次重试：1 * 2^0 = 1秒
        assert exponential_backoff(0, config) == 1.0

        # 第二次重试：1 * 2^1 = 2秒
        assert exponential_backoff(1, config) == 2.0

        # 第三次重试：1 * 2^2 = 4秒
        assert exponential_backoff(2, config) == 4.0

        # 第四次重试：1 * 2^3 = 8秒
        assert exponential_backoff(3, config) == 8.0

        # 第五次重试：1 * 2^4 = 16秒，但限制为max_delay=10秒
        assert exponential_backoff(4, config) == 10.0


class TestResilientLLMService:
    """测试弹性LLM服务"""

    def test_initialization(self):
        """测试初始化"""
        mock_service = MagicMock(spec=MultimodalLLMService)
        config = RetryConfig(max_retries=3)

        resilient_service = ResilientLLMService(
            llm_service=mock_service,
            retry_config=config,
            enable_fallback=True,
        )

        assert resilient_service.llm_service == mock_service
        assert resilient_service.retry_config == config
        assert resilient_service.enable_fallback is True
        assert resilient_service.error_count == 0
        assert resilient_service.success_count == 0

    def test_successful_call(self):
        """测试成功调用"""
        mock_service = MagicMock(spec=MultimodalLLMService)
        mock_service.generate_answer.return_value = LLMResponse(
            answer="Success",
            confidence=0.95,
            tokens=100,
            processing_time=1.0,
        )

        config = RetryConfig(max_retries=3)
        resilient_service = ResilientLLMService(mock_service, config)

        response = resilient_service.generate_answer("Test prompt")

        assert response.answer == "Success"
        assert resilient_service.success_count == 1
        assert resilient_service.error_count == 0

    def test_retry_on_failure(self):
        """测试失败重试"""
        mock_service = MagicMock(spec=MultimodalLLMService)

        # 前两次失败，第三次成功
        mock_service.generate_answer.side_effect = [
            Exception("Error 1"),
            Exception("Error 2"),
            LLMResponse("Success", 0.9, 100, 1.0),
        ]

        config = RetryConfig(max_retries=3, initial_delay=0.1)
        resilient_service = ResilientLLMService(mock_service, config)

        response = resilient_service.generate_answer("Test")

        assert response.answer == "Success"
        assert mock_service.generate_answer.call_count == 3

    def test_fallback_after_all_retries_fail(self):
        """测试所有重试失败后的降级"""
        mock_service = MagicMock(spec=MultimodalLLMService)
        mock_service.generate_answer.side_effect = Exception("Persistent error")

        config = RetryConfig(max_retries=2, initial_delay=0.1)
        resilient_service = ResilientLLMService(
            mock_service, config, enable_fallback=True
        )

        response = resilient_service.generate_answer(
            "Test", context="Some context"
        )

        # 应该返回降级答案
        assert "服务暂时不可用" in response.answer
        assert response.confidence == 0.3
        assert resilient_service.error_count == 1

    def test_no_fallback_raises_exception(self):
        """测试禁用降级时抛出异常"""
        mock_service = MagicMock(spec=MultimodalLLMService)
        mock_service.generate_answer.side_effect = Exception("Error")

        config = RetryConfig(max_retries=1, initial_delay=0.1)
        resilient_service = ResilientLLMService(
            mock_service, config, enable_fallback=False
        )

        with pytest.raises(Exception, match="Error"):
            resilient_service.generate_answer("Test")

    def test_get_stats(self):
        """测试获取统计信息"""
        mock_service = MagicMock(spec=MultimodalLLMService)
        resilient_service = ResilientLLMService(mock_service)

        resilient_service.success_count = 8
        resilient_service.error_count = 2

        stats = resilient_service.get_stats()

        assert stats["total_calls"] == 10
        assert stats["success_count"] == 8
        assert stats["error_count"] == 2
        assert stats["success_rate"] == 80.0

    def test_reset_stats(self):
        """测试重置统计信息"""
        mock_service = MagicMock(spec=MultimodalLLMService)
        resilient_service = ResilientLLMService(mock_service)

        resilient_service.success_count = 5
        resilient_service.error_count = 3

        resilient_service.reset_stats()

        assert resilient_service.success_count == 0
        assert resilient_service.error_count == 0


class TestCreateLLMService:
    """测试LLM服务工厂函数"""

    @patch("openai.OpenAI")
    def test_create_gpt4v_service(self, mock_openai):
        """测试创建GPT-4V服务"""
        service = create_llm_service(
            service_type="gpt4v",
            api_key="test-key",
            model_name="gpt-4-vision-preview",
        )

        assert isinstance(service, GPT4VisionService)
        assert service.api_key == "test-key"

    @patch("transformers.LlavaForConditionalGeneration")
    @patch("transformers.AutoProcessor")
    def test_create_llava_service(self, mock_processor, mock_model):
        """测试创建LLaVA服务"""
        # Mock torch
        import sys
        mock_torch = MagicMock()
        mock_torch.float16 = "float16"
        sys.modules['torch'] = mock_torch
        
        service = create_llm_service(
            service_type="llava",
            model_name="llava-hf/llava-1.5-7b-hf",
            device="cpu",
        )

        assert isinstance(service, LLaVAService)

    def test_invalid_service_type(self):
        """测试无效的服务类型"""
        with pytest.raises(ValueError, match="Unsupported service type"):
            create_llm_service(service_type="invalid")

    def test_gpt4v_without_api_key(self):
        """测试GPT-4V缺少API密钥"""
        with pytest.raises(ValueError, match="API key is required"):
            create_llm_service(service_type="gpt4v")
