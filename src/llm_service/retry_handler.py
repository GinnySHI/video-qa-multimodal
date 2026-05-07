"""
错误处理和重试机制

实现任务 9.2: 错误处理和重试机制
- 实现指数退避重试（最多3次）
- 处理API超时（30秒）
- 实现降级策略（返回基于检索的简单答案）
- 记录错误日志和告警
"""

import logging
import time
from functools import wraps
from typing import Any, Callable, List, Optional, TypeVar

from .service import LLMResponse, MultimodalLLMService

logger = logging.getLogger(__name__)

T = TypeVar("T")


class RetryConfig:
    """重试配置"""

    def __init__(
        self,
        max_retries: int = 3,
        initial_delay: float = 1.0,
        max_delay: float = 10.0,
        exponential_base: float = 2.0,
        timeout: float = 30.0,
    ):
        """
        初始化重试配置

        Args:
            max_retries: 最大重试次数
            initial_delay: 初始延迟（秒）
            max_delay: 最大延迟（秒）
            exponential_base: 指数退避基数
            timeout: 超时时间（秒）
        """
        self.max_retries = max_retries
        self.initial_delay = initial_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.timeout = timeout


def exponential_backoff(attempt: int, config: RetryConfig) -> float:
    """
    计算指数退避延迟时间

    Args:
        attempt: 当前尝试次数（从0开始）
        config: 重试配置

    Returns:
        延迟时间（秒）
    """
    delay = config.initial_delay * (config.exponential_base**attempt)
    return min(delay, config.max_delay)


def retry_with_exponential_backoff(
    func: Callable[..., T],
    config: RetryConfig,
    *args,
    **kwargs,
) -> T:
    """
    使用指数退避重试函数调用

    Args:
        func: 要调用的函数
        config: 重试配置
        *args: 函数参数
        **kwargs: 函数关键字参数

    Returns:
        函数返回值

    Raises:
        最后一次尝试的异常
    """
    last_exception = None

    for attempt in range(config.max_retries + 1):
        try:
            logger.info(f"Attempt {attempt + 1}/{config.max_retries + 1}")
            return func(*args, **kwargs)

        except TimeoutError as e:
            last_exception = e
            logger.warning(f"Timeout on attempt {attempt + 1}: {e}")

            if attempt < config.max_retries:
                delay = exponential_backoff(attempt, config)
                logger.info(f"Retrying after {delay:.2f}s...")
                time.sleep(delay)
            else:
                logger.error(f"All {config.max_retries + 1} attempts failed due to timeout")

        except Exception as e:
            last_exception = e
            logger.warning(f"Error on attempt {attempt + 1}: {e}")

            if attempt < config.max_retries:
                delay = exponential_backoff(attempt, config)
                logger.info(f"Retrying after {delay:.2f}s...")
                time.sleep(delay)
            else:
                logger.error(
                    f"All {config.max_retries + 1} attempts failed: {type(e).__name__}"
                )

    # 如果所有重试都失败，抛出最后一个异常
    raise last_exception


class ResilientLLMService:
    """
    具有错误处理和重试机制的多模态LLM服务包装器

    提供：
    - 指数退避重试
    - 超时处理
    - 降级策略
    - 错误日志和告警
    """

    def __init__(
        self,
        llm_service: MultimodalLLMService,
        retry_config: Optional[RetryConfig] = None,
        enable_fallback: bool = True,
    ):
        """
        初始化弹性LLM服务

        Args:
            llm_service: 底层LLM服务
            retry_config: 重试配置（如果为None，使用默认配置）
            enable_fallback: 是否启用降级策略
        """
        self.llm_service = llm_service
        self.retry_config = retry_config or RetryConfig()
        self.enable_fallback = enable_fallback
        self.error_count = 0
        self.success_count = 0

        logger.info(
            f"Initialized ResilientLLMService with max_retries={self.retry_config.max_retries}, "
            f"timeout={self.retry_config.timeout}s, fallback={enable_fallback}"
        )

    def generate_answer(
        self,
        prompt: str,
        images: Optional[List[Any]] = None,
        context: Optional[str] = None,
    ) -> LLMResponse:
        """
        生成答案（带重试和降级）

        Args:
            prompt: 提示词文本
            images: 图像列表
            context: 额外的上下文信息

        Returns:
            LLMResponse对象
        """
        try:
            # 使用重试机制调用LLM服务
            response = retry_with_exponential_backoff(
                self.llm_service.generate_answer,
                self.retry_config,
                prompt=prompt,
                images=images,
                context=context,
            )

            self.success_count += 1
            logger.info(f"LLM service call succeeded (total successes: {self.success_count})")
            return response

        except Exception as e:
            self.error_count += 1
            logger.error(
                f"LLM service call failed after all retries (total errors: {self.error_count}): {e}"
            )

            # 触发告警
            self._trigger_alert(e)

            # 如果启用降级策略，返回降级答案
            if self.enable_fallback:
                logger.info("Returning fallback answer")
                return self._generate_fallback_answer(prompt, context)
            else:
                # 否则重新抛出异常
                raise

    def _generate_fallback_answer(
        self, prompt: str, context: Optional[str] = None
    ) -> LLMResponse:
        """
        生成降级答案

        当LLM服务不可用时，返回基于检索的简单答案

        Args:
            prompt: 提示词文本
            context: 上下文信息

        Returns:
            LLMResponse对象
        """
        # 构建降级答案
        fallback_text = (
            "抱歉，由于服务暂时不可用，我无法生成详细的答案。"
            "根据检索到的视频片段，以下是相关的内容摘要：\n\n"
        )

        if context:
            # 从上下文中提取关键信息
            fallback_text += context[:500]  # 限制长度
            if len(context) > 500:
                fallback_text += "..."
        else:
            fallback_text += "未找到相关内容。"

        logger.info("Generated fallback answer")

        return LLMResponse(
            answer=fallback_text,
            confidence=0.3,  # 降级答案的置信度较低
            tokens=0,
            processing_time=0.0,
        )

    def _trigger_alert(self, error: Exception) -> None:
        """
        触发告警

        记录错误并发送告警通知

        Args:
            error: 异常对象
        """
        alert_message = (
            f"ALERT: Multimodal LLM service failure\n"
            f"Error type: {type(error).__name__}\n"
            f"Error message: {str(error)}\n"
            f"Total errors: {self.error_count}\n"
            f"Success rate: {self.success_count / (self.success_count + self.error_count) * 100:.2f}%"
        )

        logger.error(alert_message)

        # TODO: 集成告警系统（如Sentry、PagerDuty等）
        # 这里可以添加发送邮件、Slack通知等逻辑

    def get_stats(self) -> dict:
        """
        获取服务统计信息

        Returns:
            统计信息字典
        """
        total_calls = self.success_count + self.error_count
        success_rate = (
            self.success_count / total_calls * 100 if total_calls > 0 else 0.0
        )

        return {
            "total_calls": total_calls,
            "success_count": self.success_count,
            "error_count": self.error_count,
            "success_rate": success_rate,
        }

    def reset_stats(self) -> None:
        """重置统计信息"""
        self.success_count = 0
        self.error_count = 0
        logger.info("Statistics reset")


def with_timeout(timeout: float):
    """
    超时装饰器

    Args:
        timeout: 超时时间（秒）

    Returns:
        装饰器函数
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            import signal

            def timeout_handler(signum, frame):
                raise TimeoutError(f"Function call timed out after {timeout}s")

            # 设置超时信号（仅在Unix系统上可用）
            try:
                signal.signal(signal.SIGALRM, timeout_handler)
                signal.alarm(int(timeout))
                try:
                    result = func(*args, **kwargs)
                finally:
                    signal.alarm(0)  # 取消超时
                return result
            except AttributeError:
                # Windows系统不支持signal.SIGALRM，使用简单的超时检查
                logger.warning("Signal-based timeout not available, using basic timeout")
                return func(*args, **kwargs)

        return wrapper

    return decorator
