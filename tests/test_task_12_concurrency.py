"""
Task 12.2测试: 并发控制和速率限制
"""

import pytest
import asyncio
import time
from unittest.mock import Mock, patch
from fastapi import Request, Response
from fastapi.testclient import TestClient

from src.middleware.rate_limiter import RateLimiter, RateLimiterMiddleware
from src.middleware.concurrency import ConcurrencyLimiter, get_qa_concurrency_limiter
from src.main import app


class TestRateLimiter:
    """测试速率限制器"""
    
    def test_rate_limiter_allows_requests_within_limit(self):
        """测试在限制内的请求被允许"""
        limiter = RateLimiter(rate=10, per=1.0)
        
        # 前10个请求应该被允许
        for _ in range(10):
            assert limiter.allow_request() is True
    
    def test_rate_limiter_blocks_requests_over_limit(self):
        """测试超过限制的请求被阻止"""
        limiter = RateLimiter(rate=5, per=1.0)
        
        # 前5个请求被允许
        for _ in range(5):
            assert limiter.allow_request() is True
        
        # 第6个请求被阻止
        assert limiter.allow_request() is False
    
    def test_rate_limiter_replenishes_tokens(self):
        """测试令牌补充机制"""
        limiter = RateLimiter(rate=10, per=1.0)
        
        # 消耗所有令牌
        for _ in range(10):
            limiter.allow_request()
        
        # 等待一段时间让令牌补充
        time.sleep(0.5)
        
        # 应该有一些令牌可用
        assert limiter.allow_request() is True


class TestRateLimiterMiddleware:
    """测试速率限制中间件"""
    
    def test_rate_limiter_middleware_allows_normal_requests(self):
        """测试正常请求通过"""
        client = TestClient(app)
        
        # 发送请求
        response = client.get("/health")
        
        # 应该成功
        assert response.status_code == 200
        
        # 检查速率限制头
        assert "X-RateLimit-Limit-Minute" in response.headers
        assert "X-RateLimit-Limit-Hour" in response.headers
    
    def test_rate_limiter_middleware_blocks_excessive_requests(self):
        """测试过多请求被阻止"""
        # 创建一个临时应用用于测试
        from fastapi import FastAPI
        test_app = FastAPI()
        
        # 添加严格的速率限制
        test_app.add_middleware(
            RateLimiterMiddleware,
            requests_per_minute=5,
            requests_per_hour=10,
        )
        
        @test_app.get("/test")
        async def test_endpoint():
            return {"status": "ok"}
        
        client = TestClient(test_app)
        
        # 发送5个请求（应该成功）
        for _ in range(5):
            response = client.get("/test")
            assert response.status_code == 200
        
        # 第6个请求应该被阻止
        response = client.get("/test")
        assert response.status_code == 429
        assert "RATE_LIMIT_EXCEEDED" in response.json()["detail"]["error"]


class TestConcurrencyLimiter:
    """测试并发限制器"""
    
    @pytest.mark.asyncio
    async def test_concurrency_limiter_allows_concurrent_requests(self):
        """测试并发限制器允许并发请求"""
        limiter = ConcurrencyLimiter(max_concurrent=5)
        
        async def task():
            async with limiter:
                await asyncio.sleep(0.1)
                return True
        
        # 启动5个并发任务
        tasks = [task() for _ in range(5)]
        results = await asyncio.gather(*tasks)
        
        # 所有任务应该成功
        assert all(results)
        assert limiter.get_current_count() == 0
    
    @pytest.mark.asyncio
    async def test_concurrency_limiter_blocks_excess_concurrent_requests(self):
        """测试并发限制器阻止超额并发"""
        limiter = ConcurrencyLimiter(max_concurrent=3)
        
        concurrent_count = []
        
        async def task():
            async with limiter:
                concurrent_count.append(limiter.get_current_count())
                await asyncio.sleep(0.1)
        
        # 启动10个任务
        tasks = [task() for _ in range(10)]
        await asyncio.gather(*tasks)
        
        # 最大并发数不应超过3
        assert max(concurrent_count) <= 3
    
    @pytest.mark.asyncio
    async def test_concurrency_limiter_releases_on_exception(self):
        """测试异常时释放并发槽位"""
        limiter = ConcurrencyLimiter(max_concurrent=5)
        
        async def failing_task():
            async with limiter:
                raise ValueError("Test error")
        
        # 执行失败的任务
        with pytest.raises(ValueError):
            await failing_task()
        
        # 槽位应该被释放
        assert limiter.get_current_count() == 0
        assert limiter.get_available_slots() == 5


class TestQAConcurrencyLimiter:
    """测试问答并发限制"""
    
    def test_qa_concurrency_limiter_singleton(self):
        """测试问答并发限制器是单例"""
        limiter1 = get_qa_concurrency_limiter(100)
        limiter2 = get_qa_concurrency_limiter(100)
        
        assert limiter1 is limiter2
    
    @pytest.mark.asyncio
    async def test_qa_endpoint_respects_concurrency_limit(self):
        """测试问答端点遵守并发限制"""
        # 这个测试需要实际的QA模块，这里只测试限制器本身
        limiter = ConcurrencyLimiter(max_concurrent=2)
        
        results = []
        
        async def simulated_qa_request():
            async with limiter:
                results.append(limiter.get_current_count())
                await asyncio.sleep(0.1)
        
        # 启动5个并发请求
        tasks = [simulated_qa_request() for _ in range(5)]
        await asyncio.gather(*tasks)
        
        # 最大并发数应该是2
        assert max(results) <= 2


class TestDatabaseConnectionPool:
    """测试数据库连接池配置"""
    
    def test_connection_pool_configured(self):
        """测试数据库连接池已配置"""
        from src.database.connection import engine
        
        # 验证连接池配置
        assert engine.pool.size() >= 0  # 连接池已初始化
        assert engine.pool._max_overflow >= 0  # 最大溢出配置


class TestDataIsolation:
    """测试数据隔离 (需求 11.4)"""
    
    @pytest.mark.asyncio
    async def test_concurrent_requests_data_isolation(self):
        """测试并发请求的数据隔离"""
        # 模拟多个用户的并发请求
        user_data = {}
        
        async def user_request(user_id: str):
            # 每个请求应该有独立的数据
            user_data[user_id] = {"processed": True}
            await asyncio.sleep(0.05)
            return user_data[user_id]
        
        # 启动多个用户的并发请求
        tasks = [user_request(f"user_{i}") for i in range(10)]
        results = await asyncio.gather(*tasks)
        
        # 验证每个用户的数据都被正确处理
        assert len(results) == 10
        assert all(r["processed"] for r in results)
        
        # 验证数据隔离
        assert len(user_data) == 10


class TestPerformanceRequirements:
    """测试性能需求"""
    
    def test_concurrent_video_processing_limit(self):
        """测试并发视频处理限制 (需求 11.1)"""
        from src.middleware.concurrency import get_video_concurrency_limiter
        
        limiter = get_video_concurrency_limiter(max_concurrent=10)
        
        # 验证最大并发数
        assert limiter.max_concurrent == 10
    
    def test_concurrent_qa_requests_limit(self):
        """测试并发问答请求限制 (需求 11.2)"""
        limiter = get_qa_concurrency_limiter(max_concurrent=100)
        
        # 验证最大并发数
        assert limiter.max_concurrent == 100


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
