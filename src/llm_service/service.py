"""
多模态大模型服务接口实现

实现任务 9.1: 模型服务接口
- 定义统一的多模态LLM接口
- 实现GPT-4V API调用（使用OpenAI SDK）
- 或实现LLaVA本地推理（使用transformers）
- 支持同时处理文本和多张图像（最多10张）
- 实现请求和响应的序列化
"""

import base64
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from io import BytesIO
from typing import List, Optional, Union

from PIL import Image

logger = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    """
    多模态大模型响应

    Attributes:
        answer: 生成的答案文本
        confidence: 置信度分数 (0-1)
        tokens: 使用的token数量
        processing_time: 处理时间（秒）
    """

    answer: str
    confidence: float
    tokens: int
    processing_time: float

    def __post_init__(self):
        """验证响应数据"""
        if not 0 <= self.confidence <= 1:
            raise ValueError(f"Confidence must be between 0 and 1, got {self.confidence}")
        if self.tokens < 0:
            raise ValueError(f"Tokens must be non-negative, got {self.tokens}")
        if self.processing_time < 0:
            raise ValueError(
                f"Processing time must be non-negative, got {self.processing_time}"
            )


class MultimodalLLMService(ABC):
    """
    多模态大模型服务抽象基类

    定义统一的接口，支持不同的后端实现（GPT-4V、LLaVA等）
    """

    def __init__(self, max_images: int = 10, timeout: float = 30.0):
        """
        初始化服务

        Args:
            max_images: 支持的最大图像数量
            timeout: API调用超时时间（秒）
        """
        self.max_images = max_images
        self.timeout = timeout
        logger.info(
            f"Initialized {self.__class__.__name__} with max_images={max_images}, timeout={timeout}s"
        )

    @abstractmethod
    def generate_answer(
        self,
        prompt: str,
        images: Optional[List[Union[bytes, Image.Image]]] = None,
        context: Optional[str] = None,
    ) -> LLMResponse:
        """
        生成答案

        Args:
            prompt: 提示词文本
            images: 图像列表（最多max_images张），可以是字节数组或PIL Image对象
            context: 额外的上下文信息

        Returns:
            LLMResponse对象

        Raises:
            ValueError: 如果图像数量超过限制
            TimeoutError: 如果请求超时
            RuntimeError: 如果API调用失败
        """
        pass

    def _validate_images(self, images: Optional[List[Union[bytes, Image.Image]]]) -> None:
        """
        验证图像输入

        Args:
            images: 图像列表

        Raises:
            ValueError: 如果图像数量超过限制
        """
        if images is not None and len(images) > self.max_images:
            raise ValueError(
                f"Number of images ({len(images)}) exceeds maximum ({self.max_images})"
            )

    def _image_to_base64(self, image: Union[bytes, Image.Image]) -> str:
        """
        将图像转换为base64编码

        Args:
            image: 图像（字节数组或PIL Image对象）

        Returns:
            base64编码的字符串
        """
        if isinstance(image, bytes):
            return base64.b64encode(image).decode("utf-8")
        elif isinstance(image, Image.Image):
            buffer = BytesIO()
            image.save(buffer, format="PNG")
            return base64.b64encode(buffer.getvalue()).decode("utf-8")
        else:
            raise TypeError(f"Unsupported image type: {type(image)}")


class GPT4VisionService(MultimodalLLMService):
    """
    GPT-4 Vision API服务实现

    使用OpenAI SDK调用GPT-4V模型
    """

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4-vision-preview",
        max_images: int = 10,
        timeout: float = 30.0,
        max_tokens: int = 500,
    ):
        """
        初始化GPT-4V服务

        Args:
            api_key: OpenAI API密钥
            model: 模型名称
            max_images: 支持的最大图像数量
            timeout: API调用超时时间（秒）
            max_tokens: 最大生成token数
        """
        super().__init__(max_images, timeout)
        self.api_key = api_key
        self.model = model
        self.max_tokens = max_tokens

        # 延迟导入OpenAI SDK
        try:
            from openai import OpenAI

            self.client = OpenAI(api_key=api_key, timeout=timeout)
            logger.info(f"Initialized GPT-4V service with model: {model}")
        except ImportError:
            raise ImportError(
                "OpenAI SDK not installed. Install with: pip install openai"
            )

    def generate_answer(
        self,
        prompt: str,
        images: Optional[List[Union[bytes, Image.Image]]] = None,
        context: Optional[str] = None,
    ) -> LLMResponse:
        """
        使用GPT-4V生成答案

        Args:
            prompt: 提示词文本
            images: 图像列表
            context: 额外的上下文信息

        Returns:
            LLMResponse对象
        """
        start_time = time.time()

        # 验证输入
        self._validate_images(images)

        # 构建消息内容
        content = []

        # 添加上下文
        if context:
            content.append({"type": "text", "text": f"Context: {context}\n\n"})

        # 添加提示词
        content.append({"type": "text", "text": prompt})

        # 添加图像
        if images:
            for i, image in enumerate(images):
                base64_image = self._image_to_base64(image)
                content.append(
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{base64_image}",
                            "detail": "auto",
                        },
                    }
                )
                logger.debug(f"Added image {i+1}/{len(images)} to request")

        # 调用API
        try:
            logger.info(f"Calling GPT-4V API with {len(images) if images else 0} images")
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": content}],
                max_tokens=self.max_tokens,
            )

            # 提取响应
            answer_text = response.choices[0].message.content
            tokens_used = response.usage.total_tokens
            processing_time = time.time() - start_time

            # 计算置信度（基于finish_reason）
            confidence = 1.0 if response.choices[0].finish_reason == "stop" else 0.8

            logger.info(
                f"GPT-4V response received: {tokens_used} tokens, {processing_time:.2f}s"
            )

            return LLMResponse(
                answer=answer_text,
                confidence=confidence,
                tokens=tokens_used,
                processing_time=processing_time,
            )

        except Exception as e:
            processing_time = time.time() - start_time
            logger.error(f"GPT-4V API call failed after {processing_time:.2f}s: {e}")
            raise RuntimeError(f"GPT-4V API call failed: {e}")


class LLaVAService(MultimodalLLMService):
    """
    LLaVA本地推理服务实现

    使用transformers库进行本地推理
    """

    def __init__(
        self,
        model_name: str = "llava-hf/llava-1.5-7b-hf",
        device: str = "cuda",
        max_images: int = 10,
        timeout: float = 30.0,
        max_new_tokens: int = 500,
    ):
        """
        初始化LLaVA服务

        Args:
            model_name: 模型名称
            device: 设备（cuda或cpu）
            max_images: 支持的最大图像数量
            timeout: 推理超时时间（秒）
            max_new_tokens: 最大生成token数
        """
        super().__init__(max_images, timeout)
        self.model_name = model_name
        self.device = device
        self.max_new_tokens = max_new_tokens

        # 延迟导入transformers
        try:
            from transformers import AutoProcessor, LlavaForConditionalGeneration
            import torch

            logger.info(f"Loading LLaVA model: {model_name}")
            self.processor = AutoProcessor.from_pretrained(model_name)
            self.model = LlavaForConditionalGeneration.from_pretrained(
                model_name, torch_dtype=torch.float16
            ).to(device)
            self.torch = torch
            logger.info(f"LLaVA model loaded on {device}")

        except ImportError:
            raise ImportError(
                "Transformers not installed. Install with: pip install transformers torch"
            )

    def generate_answer(
        self,
        prompt: str,
        images: Optional[List[Union[bytes, Image.Image]]] = None,
        context: Optional[str] = None,
    ) -> LLMResponse:
        """
        使用LLaVA生成答案

        Args:
            prompt: 提示词文本
            images: 图像列表
            context: 额外的上下文信息

        Returns:
            LLMResponse对象
        """
        start_time = time.time()

        # 验证输入
        self._validate_images(images)

        # 转换图像为PIL Image对象
        pil_images = []
        if images:
            for image in images:
                if isinstance(image, bytes):
                    pil_images.append(Image.open(BytesIO(image)))
                elif isinstance(image, Image.Image):
                    pil_images.append(image)
                else:
                    raise TypeError(f"Unsupported image type: {type(image)}")

        # 构建完整提示词
        full_prompt = ""
        if context:
            full_prompt += f"Context: {context}\n\n"
        full_prompt += prompt

        # LLaVA通常只支持单张图像，这里我们使用第一张图像
        # 如果需要处理多张图像，需要多次调用或使用其他策略
        if pil_images:
            image = pil_images[0]
            if len(pil_images) > 1:
                logger.warning(
                    f"LLaVA only supports single image, using first of {len(pil_images)} images"
                )
        else:
            # 如果没有图像，创建一个空白图像
            image = Image.new("RGB", (224, 224), color="white")

        try:
            logger.info("Running LLaVA inference")

            # 准备输入
            inputs = self.processor(
                text=full_prompt, images=image, return_tensors="pt"
            ).to(self.device)

            # 生成答案
            with self.torch.no_grad():
                output = self.model.generate(
                    **inputs,
                    max_new_tokens=self.max_new_tokens,
                    do_sample=False,
                )

            # 解码输出
            answer_text = self.processor.decode(output[0], skip_special_tokens=True)

            # 移除输入提示词（LLaVA会重复输入）
            if answer_text.startswith(full_prompt):
                answer_text = answer_text[len(full_prompt) :].strip()

            processing_time = time.time() - start_time
            tokens_used = len(output[0])

            # 本地推理的置信度设为0.9
            confidence = 0.9

            logger.info(
                f"LLaVA inference completed: {tokens_used} tokens, {processing_time:.2f}s"
            )

            return LLMResponse(
                answer=answer_text,
                confidence=confidence,
                tokens=tokens_used,
                processing_time=processing_time,
            )

        except Exception as e:
            processing_time = time.time() - start_time
            logger.error(f"LLaVA inference failed after {processing_time:.2f}s: {e}")
            raise RuntimeError(f"LLaVA inference failed: {e}")


def create_llm_service(
    service_type: str = "gpt4v",
    api_key: Optional[str] = None,
    model_name: Optional[str] = None,
    device: str = "cuda",
    max_images: int = 10,
    timeout: float = 30.0,
    **kwargs
) -> MultimodalLLMService:
    """
    工厂函数：创建多模态LLM服务实例

    Args:
        service_type: 服务类型（"gpt4v", "llava", "gemini", "huggingface", "ollama"）
        api_key: API密钥（GPT-4V和Gemini需要）
        model_name: 模型名称（可选）
        device: 设备（本地模型需要）
        max_images: 支持的最大图像数量
        timeout: 超时时间（秒）
        **kwargs: 其他参数

    Returns:
        MultimodalLLMService实例

    Raises:
        ValueError: 如果服务类型不支持
    """
    service_type = service_type.lower()
    
    if service_type == "gpt4v":
        if not api_key:
            raise ValueError("API key is required for GPT-4V service")
        return GPT4VisionService(
            api_key=api_key,
            model=model_name or "gpt-4-vision-preview",
            max_images=max_images,
            timeout=timeout,
        )
    elif service_type == "llava":
        return LLaVAService(
            model_name=model_name or "llava-hf/llava-1.5-7b-hf",
            device=device,
            max_images=max_images,
            timeout=timeout,
        )
    elif service_type == "gemini":
        if not api_key:
            raise ValueError("API key is required for Gemini service")
        from .gemini_service import GeminiService
        return GeminiService(
            api_key=api_key,
            model_name=model_name or "gemini-pro-vision",
            max_images=max_images,
            timeout=timeout,
            **kwargs
        )
    elif service_type == "huggingface":
        from .gemini_service import HuggingFaceService
        return HuggingFaceService(
            model_name=model_name or "Salesforce/blip-image-captioning-base",
            device=device,
            max_images=max_images,
            timeout=timeout,
            hf_token=kwargs.get('hf_token'),
        )
    elif service_type == "ollama":
        from .gemini_service import OllamaService
        return OllamaService(
            model_name=model_name or "llava",
            base_url=kwargs.get('base_url', "http://localhost:11434"),
            max_images=max_images,
            timeout=timeout,
        )
    elif service_type == "glm":
        if not api_key:
            raise ValueError("API key is required for GLM service")
        from .gemini_service import GLMService
        return GLMService(
            api_key=api_key,
            model_name=model_name or "glm-4v-flash",
            max_images=max_images,
            timeout=timeout,
            **kwargs
        )
    else:
        raise ValueError(
            f"Unsupported service type: {service_type}. Choose from: 'gpt4v', 'llava', 'gemini', 'huggingface', 'ollama', 'glm'"
        )
