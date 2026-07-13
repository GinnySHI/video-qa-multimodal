"""
速率限制中间件 - Task 12.2
实现请求限流和速率限制 (需求 16.5)
"""

import logging
import time
from typing import Callable, Dict
from collections import defaultdict
from threading import Lock

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

logger = logging.getLogger(__name__)


class RateLimiter:
    """
    令牌桶算法实现的速率限制器
    """
    
    def __init__(self, rate: int, per: float):
        """
        初始化速率限制器
        
        Args:
            rate: 允许的请求数量
            per: 时间窗口（秒）
        """
        self.rate = rate
        self.per = per
        self.allowance = rate
        self.last_check = time.time()
        self.lock = Lock()
    
    def allow_request(self) -> bool:
        """
        检查是否允许请求
        
        Returns:
            是否允许请求
        """
        with self.lock:
            current = time.time()
            time_passed = current - self.last_check
            self.last_check = current
            
            # 补充令牌
            self.allowance += time_passed * (self.rate / self.per)
            
            # 令牌数不能超过最大值
            if self.allowance > self.rate:
                self.allowance = self.rate
            
            # 检查是否有足够的令牌
            if self.allowance < 1.0:
                return False
            else:
                self.allowance -= 1.0
                return True


class RateLimiterMiddleware(BaseHTTPMiddleware):
    """
    FastAPI速率限制中间件 (Task 12.2)
    
    实现基于IP地址的请求速率限制
    """
    
    def __init__(
        self,
        app: ASGIApp,
        requests_per_minute: int = 60,
        requests_per_hour: int = 1000,
    ):
        """
        初始化速率限制中间件
        
        Args:
            app: ASGI应用
            requests_per_minute: 每分钟允许的请求数
            requests_per_hour: 每小时允许的请求数
        """
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        self.requests_per_hour = requests_per_hour
        
        # 存储每个IP的速率限制器
        self.minute_limiters: Dict[str, RateLimiter] = defaultdict(
            lambda: RateLimiter(requests_per_minute, 60.0)
        )
        self.hour_limiters: Dict[str, RateLimiter] = defaultdict(
            lambda: RateLimiter(requests_per_hour, 3600.0)
        )
        
        logger.info(
            f"Rate limiter initialized: {requests_per_minute} req/min, "
            f"{requests_per_hour} req/hour"
        )
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """
        处理请求并应用速率限制
        
        Args:
            request: HTTP请求
            call_next: 下一个中间件或路由处理器
            
        Returns:
            HTTP响应
            
        超过限制时直接返回带 ``Retry-After`` 的429 JSON响应。
        """
        # 获取客户端IP
        client_ip = request.client.host if request.client else "unknown"
        
        # 跳过健康检查端点
        if request.url.path in ["/health", "/api/health", "/api/qa/health"]:
            return await call_next(request)
        
        # 检查分钟级速率限制
        minute_limiter = self.minute_limiters[client_ip]
        if not minute_limiter.allow_request():
            logger.warning(f"Rate limit exceeded for IP {client_ip} (per minute)")
            detail = {
                "error": "RATE_LIMIT_EXCEEDED",
                "message": f"请求频率过高，请稍后重试（限制：{self.requests_per_minute}次/分钟）",
                "retry_after": 60,
            }
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": detail},
                headers={"Retry-After": "60"},
            )
        
        # 检查小时级速率限制
        hour_limiter = self.hour_limiters[client_ip]
        if not hour_limiter.allow_request():
            logger.warning(f"Rate limit exceeded for IP {client_ip} (per hour)")
            detail = {
                "error": "RATE_LIMIT_EXCEEDED",
                "message": f"请求频率过高，请稍后重试（限制：{self.requests_per_hour}次/小时）",
                "retry_after": 3600,
            }
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": detail},
                headers={"Retry-After": "3600"},
            )
        
        # 处理请求
        response = await call_next(request)
        
        # 添加速率限制头
        response.headers["X-RateLimit-Limit-Minute"] = str(self.requests_per_minute)
        response.headers["X-RateLimit-Limit-Hour"] = str(self.requests_per_hour)
        response.headers["X-RateLimit-Remaining-Minute"] = str(int(minute_limiter.allowance))
        response.headers["X-RateLimit-Remaining-Hour"] = str(int(hour_limiter.allowance))
        
        return response
