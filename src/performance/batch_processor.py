"""
批处理优化 - Task 12.3
实现批处理以减少API调用和提高效率 (需求 12.3)
"""

import logging
from typing import Any, Callable, List, Optional, TypeVar
import asyncio

logger = logging.getLogger(__name__)

T = TypeVar('T')
R = TypeVar('R')


class BatchProcessor:
    """
    批处理器 (Task 12.3)
    
    将多个请求批量处理以提高效率
    """
    
    def __init__(self, batch_size: int = 32, timeout: float = 0.1):
        """
        初始化批处理器
        
        Args:
            batch_size: 批处理大小
            timeout: 批处理超时时间（秒）
        """
        self.batch_size = batch_size
        self.timeout = timeout
        self.queue: List[Any] = []
        self.results: List[Any] = []
        
        logger.info(f"BatchProcessor initialized with batch_size={batch_size}, timeout={timeout}s")
    
    def process_batch(
        self,
        items: List[T],
        processor: Callable[[List[T]], List[R]],
        batch_size: Optional[int] = None
    ) -> List[R]:
        """
        批量处理项目
        
        Args:
            items: 待处理项目列表
            processor: 处理函数
            batch_size: 批处理大小（可选，默认使用初始化值）
            
        Returns:
            处理结果列表
        """
        if batch_size is None:
            batch_size = self.batch_size
        
        results = []
        
        for i in range(0, len(items), batch_size):
            batch = items[i:i + batch_size]
            batch_results = processor(batch)
            results.extend(batch_results)
        
        logger.debug(f"Processed {len(items)} items in {len(items) // batch_size + 1} batches")
        
        return results
    
    async def process_batch_async(
        self,
        items: List[T],
        processor: Callable[[List[T]], asyncio.Future[List[R]]],
        batch_size: Optional[int] = None
    ) -> List[R]:
        """
        异步批量处理项目
        
        Args:
            items: 待处理项目列表
            processor: 异步处理函数
            batch_size: 批处理大小（可选）
            
        Returns:
            处理结果列表
        """
        if batch_size is None:
            batch_size = self.batch_size
        
        tasks = []
        
        for i in range(0, len(items), batch_size):
            batch = items[i:i + batch_size]
            task = processor(batch)
            tasks.append(task)
        
        # 并发执行所有批次
        batch_results = await asyncio.gather(*tasks)
        
        # 合并结果
        results = []
        for batch_result in batch_results:
            results.extend(batch_result)
        
        logger.debug(f"Processed {len(items)} items in {len(tasks)} async batches")
        
        return results


def create_batches(items: List[T], batch_size: int) -> List[List[T]]:
    """
    将列表分割成批次
    
    Args:
        items: 项目列表
        batch_size: 批处理大小
        
    Returns:
        批次列表
    """
    batches = []
    for i in range(0, len(items), batch_size):
        batches.append(items[i:i + batch_size])
    return batches
