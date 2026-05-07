"""
LLM服务实现：Google Gemini（REST API）和智谱 GLM-4V

支持通过环境变量 LLM_SERVICE_TYPE 切换：
  - gemini: Google Gemini REST API（需代理）
  - glm:    智谱 GLM-4V API（国内直连）
"""

import base64
import io
import json
import logging
import os
import time
from typing import List, Optional, Union

from PIL import Image

from .service import MultimodalLLMService, LLMResponse

logger = logging.getLogger(__name__)


class GeminiService(MultimodalLLMService):
    """
    Google Gemini服务实现（REST API）
    
    使用requests直接调用REST API，支持HTTP_PROXY/HTTPS_PROXY代理
    """

    def __init__(
        self,
        api_key: str,
        model_name: str = "gemini-1.5-flash",
        max_images: int = 10,
        timeout: float = 30.0,
        max_tokens: int = 1000,
        temperature: float = 0.7,
    ):
        super().__init__(max_images, timeout)
        self.api_key = api_key
        # 兼容旧模型名
        if model_name in ("gemini-pro-vision", "gemini-pro", "gemini-1.5-flash"):
            model_name = "gemini-2.0-flash"
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.base_url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"

        # 读取代理配置
        proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")
        self.proxies = {"https": proxy, "http": proxy} if proxy else None

        logger.info(f"Initialized Gemini REST service with model: {model_name}, proxy: {proxy}")

    def generate_answer(
        self,
        prompt: str,
        images: Optional[List[Union[bytes, Image.Image]]] = None,
        context: Optional[str] = None,
    ) -> LLMResponse:
        import requests
        start_time = time.time()
        if context:
            text_parts.append({"text": f"上下文信息: {context}\n\n"})
        text_parts.append({"text": prompt})

        # 构建图像内容
        image_parts = []
        if images:
            for image in images[:self.max_images]:
                if isinstance(image, bytes):
                    img_bytes = image
                elif isinstance(image, Image.Image):
                    buf = io.BytesIO()
                    image.save(buf, format="JPEG")
                    img_bytes = buf.getvalue()
                else:
                    continue
                image_parts.append({
                    "inline_data": {
                        "mime_type": "image/jpeg",
                        "data": base64.b64encode(img_bytes).decode("utf-8")
                    }
                })

        parts = text_parts + image_parts

        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {
                "maxOutputTokens": self.max_tokens,
                "temperature": self.temperature,
            }
        }

        try:
            logger.info(f"Calling Gemini REST API with {len(image_parts)} images")
            resp = requests.post(
                self.base_url,
                params={"key": self.api_key},
                json=payload,
                proxies=self.proxies,
                timeout=self.timeout,
                verify=True,
            )
            resp.raise_for_status()
            data = resp.json()

            answer_text = data["candidates"][0]["content"]["parts"][0]["text"]
            processing_time = time.time() - start_time
            tokens_used = len(answer_text.split())

            logger.info(f"Gemini response: ~{tokens_used} tokens, {processing_time:.2f}s")
            return LLMResponse(
                answer=answer_text,
                confidence=0.8,
                tokens=tokens_used,
                processing_time=processing_time,
            )

        except Exception as e:
            processing_time = time.time() - start_time
            logger.error(f"Gemini API call failed after {processing_time:.2f}s: {e}")
            raise RuntimeError(f"Gemini API call failed: {e}")


class HuggingFaceService(MultimodalLLMService):
    """
    Hugging Face多模态服务实现
    
    使用transformers库调用Hugging Face模型
    """

    def __init__(
        self,
        model_name: str = "Salesforce/blip-image-captioning-base",
        device: str = "cpu",
        max_images: int = 5,
        timeout: float = 30.0,
        hf_token: Optional[str] = None,
    ):
        """
        初始化Hugging Face服务

        Args:
            model_name: 模型名称
            device: 设备（cuda或cpu）
            max_images: 支持的最大图像数量
            timeout: 推理超时时间（秒）
            hf_token: Hugging Face访问令牌（可选）
        """
        super().__init__(max_images, timeout)
        self.model_name = model_name
        self.device = device
        self.hf_token = hf_token

        # 延迟导入transformers
        try:
            from transformers import pipeline
            import torch

            logger.info(f"Loading Hugging Face model: {model_name}")
            
            # 设置认证令牌
            kwargs = {}
            if hf_token:
                kwargs['use_auth_token'] = hf_token

            # 创建pipeline
            self.pipeline = pipeline(
                "image-to-text",
                model=model_name,
                device=0 if device == "cuda" and torch.cuda.is_available() else -1,
                **kwargs
            )
            
            logger.info(f"Hugging Face model loaded on {device}")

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
        使用Hugging Face模型生成答案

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
                    pil_images.append(Image.open(io.BytesIO(image)))
                elif isinstance(image, Image.Image):
                    pil_images.append(image)
                else:
                    raise TypeError(f"Unsupported image type: {type(image)}")

        try:
            logger.info("Running Hugging Face inference")

            # 处理图像（大多数HF模型只支持单张图像）
            if pil_images:
                image = pil_images[0]
                if len(pil_images) > 1:
                    logger.warning(
                        f"HF model only supports single image, using first of {len(pil_images)} images"
                    )
            else:
                # 如果没有图像，创建一个空白图像
                image = Image.new("RGB", (224, 224), color="white")

            # 生成描述
            result = self.pipeline(image)
            
            # 提取生成的文本
            if isinstance(result, list) and len(result) > 0:
                generated_text = result[0].get('generated_text', '')
            else:
                generated_text = str(result)

            # 结合提示词和上下文生成最终答案
            answer_parts = []
            if context:
                answer_parts.append(f"基于上下文: {context}")
            
            answer_parts.append(f"图像描述: {generated_text}")
            
            if prompt and prompt.lower() not in generated_text.lower():
                answer_parts.append(f"针对问题 '{prompt}': {generated_text}")

            answer_text = "\n".join(answer_parts)

            processing_time = time.time() - start_time
            tokens_used = len(answer_text.split())

            # HF模型的置信度设为0.7
            confidence = 0.7

            logger.info(
                f"HF inference completed: {tokens_used} tokens, {processing_time:.2f}s"
            )

            return LLMResponse(
                answer=answer_text,
                confidence=confidence,
                tokens=tokens_used,
                processing_time=processing_time,
            )

        except Exception as e:
            processing_time = time.time() - start_time
            logger.error(f"HF inference failed after {processing_time:.2f}s: {e}")
            raise RuntimeError(f"HF inference failed: {e}")


class OllamaService(MultimodalLLMService):
    """
    Ollama本地服务实现
    
    使用Ollama API调用本地多模态模型
    """

    def __init__(
        self,
        model_name: str = "llava",
        base_url: str = "http://localhost:11434",
        max_images: int = 10,
        timeout: float = 60.0,
    ):
        """
        初始化Ollama服务

        Args:
            model_name: 模型名称
            base_url: Ollama服务地址
            max_images: 支持的最大图像数量
            timeout: API调用超时时间（秒）
        """
        super().__init__(max_images, timeout)
        self.model_name = model_name
        self.base_url = base_url

        # 延迟导入ollama
        try:
            import ollama

            self.client = ollama.Client(host=base_url)
            logger.info(f"Initialized Ollama service with model: {model_name}")
        except ImportError:
            raise ImportError(
                "Ollama Python client not installed. Install with: pip install ollama"
            )

    def generate_answer(
        self,
        prompt: str,
        images: Optional[List[Union[bytes, Image.Image]]] = None,
        context: Optional[str] = None,
    ) -> LLMResponse:
        """
        使用Ollama生成答案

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

        # 构建完整提示词
        full_prompt = ""
        if context:
            full_prompt += f"上下文信息: {context}\n\n"
        full_prompt += prompt

        # 转换图像为base64
        image_data = []
        if images:
            for image in images:
                if isinstance(image, bytes):
                    image_data.append(base64.b64encode(image).decode('utf-8'))
                elif isinstance(image, Image.Image):
                    buffer = io.BytesIO()
                    image.save(buffer, format="PNG")
                    image_data.append(base64.b64encode(buffer.getvalue()).decode('utf-8'))
                else:
                    raise TypeError(f"Unsupported image type: {type(image)}")

        try:
            logger.info(f"Calling Ollama API with {len(images) if images else 0} images")

            # 调用Ollama API
            response = self.client.generate(
                model=self.model_name,
                prompt=full_prompt,
                images=image_data if image_data else None,
                stream=False
            )

            answer_text = response['response']
            processing_time = time.time() - start_time

            # 估算token数量
            tokens_used = len(answer_text.split())

            # Ollama本地推理的置信度设为0.9
            confidence = 0.9

            logger.info(
                f"Ollama response received: {tokens_used} tokens, {processing_time:.2f}s"
            )

            return LLMResponse(
                answer=answer_text,
                confidence=confidence,
                tokens=tokens_used,
                processing_time=processing_time,
            )

        except Exception as e:
            processing_time = time.time() - start_time
            logger.error(f"Ollama API call failed after {processing_time:.2f}s: {e}")
            raise RuntimeError(f"Ollama API call failed: {e}")


class GLMService(MultimodalLLMService):
    """
    智谱 GLM-4V 服务实现（OpenAI 兼容格式，使用 urllib 标准库）

    国内直连，无需代理。
    支持图文多模态（glm-4v-flash）和纯文本（glm-4-flash）。
    """

    def __init__(
        self,
        api_key: str,
        model_name: str = "glm-4v-flash",
        max_images: int = 5,
        timeout: float = 30.0,
        max_tokens: int = 1000,
        temperature: float = 0.7,
    ):
        super().__init__(max_images, timeout)
        self.api_key = api_key
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.base_url = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
        logger.info(f"Initialized GLM service with model: {model_name}")

    def generate_answer(
        self,
        prompt: str,
        images: Optional[List[Union[bytes, Image.Image]]] = None,
        context: Optional[str] = None,
    ) -> LLMResponse:
        import urllib.request
        import urllib.error

        start_time = time.time()
        self._validate_images(images)

        # 构建消息内容
        content = []

        # 文本部分
        text = prompt
        if context:
            text = f"上下文信息: {context}\n\n{prompt}"
        content.append({"type": "text", "text": text})

        # 图像部分（base64）
        if images:
            for image in images[:self.max_images]:
                if isinstance(image, bytes):
                    img_bytes = image
                elif isinstance(image, Image.Image):
                    buf = io.BytesIO()
                    image.save(buf, format="JPEG")
                    img_bytes = buf.getvalue()
                else:
                    continue
                b64 = base64.b64encode(img_bytes).decode("utf-8")
                content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{b64}"}
                })

        payload = json.dumps({
            "model": self.model_name,
            "messages": [{"role": "user", "content": content}],
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }).encode("utf-8")

        req = urllib.request.Request(
            self.base_url,
            data=payload,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            logger.info(f"Calling GLM API ({self.model_name}) with {len(images) if images else 0} images")
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            answer_text = data["choices"][0]["message"]["content"]
            processing_time = time.time() - start_time
            tokens_used = data.get("usage", {}).get("completion_tokens", len(answer_text.split()))

            logger.info(f"GLM response: {tokens_used} tokens, {processing_time:.2f}s")
            return LLMResponse(
                answer=answer_text,
                confidence=0.85,
                tokens=tokens_used,
                processing_time=processing_time,
            )

        except Exception as e:
            processing_time = time.time() - start_time
            logger.error(f"GLM API call failed after {processing_time:.2f}s: {e}")
            raise RuntimeError(f"GLM API call failed: {e}")
