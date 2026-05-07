"""
并发控制模块 - Task 12.2
实现并发请求限制和数据隔离 (需求 11.2, 11.4)
"""

import logging
import asyncio
from typing import Optional
from threading import Semaphore

logger = logging.getLogger(__name__)


class ConcurrencyLimiter:
    """
    并发限制器
    
    使用信号量控制并发请求数量
    """
    
    def __init__(self, max_concurrent: int):
        """
        初始化并发限制器
        
        Args:
            max_concurrent: 最大并发数
        """
        self.max_concurrent = max_concurrent
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.current_count = 0
        
        logger.info(f"Concurrency limiter initialized with max_concurrent={max_concurrent}")
    
    async def __aenter__(self):
        """进入上下文管理器"""
        await self.semaphore.acquire()
        self.current_count += 1
        logger.debug(f"Acquired semaphore, current concurrent: {self.current_count}")
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """退出上下文管理器"""
        self.semaphore.release()
        self.current_count -= 1
        logger.debug(f"Released semaphore, current concurrent: {self.current_count}")
    
    def get_current_count(self) -> int:
        """获取当前并发数"""
        return self.current_count
    
    def get_available_slots(self) -> int:
        """获取可用槽位数"""
        return self.max_concurrent - self.current_count


# 全局并发限制器实例
qa_concurrency_limiter: Optional[ConcurrencyLimiter] = None
video_concurrency_limiter: Optional[ConcurrencyLimiter] = None


def get_qa_concurrency_limiter(max_concurrent: int = 100) -> ConcurrencyLimiter:
    """
    获取问答并发限制器 (需求 11.2)
    
    Args:
        max_concurrent: 最大并发问答请求数
        
    Returns:
        并发限制器实例
    """
    global qa_concurrency_limiter
    
    if qa_concurrency_limiter is None:
        qa_concurrency_limiter = ConcurrencyLimiter(max_concurrent)
    
    return qa_concurrency_limiter


def get_video_concurrency_limiter(max_concurrent: int = 10) -> ConcurrencyLimiter:
    """
    获取视频处理并发限制器 (需求 11.1)
    
    Args:
        max_concurrent: 最大并发视频处理数
        
    Returns:
        并发限制器实例
    """
    global video_concurrency_limiter
    
    if video_concurrency_limiter is None:
        video_concurrency_limiter = ConcurrencyLimiter(max_concurrent)
    
    return video_concurrency_limiter
