"""
Prometheus指标收集模块 - Task 13.2
实现性能指标收集和监控 (需求 17.1, 17.2, 17.3)
"""

import logging
import time
from typing import Callable

from fastapi import Request, Response
from prometheus_client import (
    Counter,
    Histogram,
    Gauge,
    generate_latest,
    CONTENT_TYPE_LATEST,
)
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

logger = logging.getLogger(__name__)

# ============ API请求指标 ============

# HTTP请求总数
http_requests_total = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"]
)

# HTTP请求延迟
http_request_duration_seconds = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency",
    ["method", "endpoint"],
    buckets=(0.01, 0.05, 0.1, 0.5, 1.0, 2.5, 5.0, 10.0)
)

# 当前正在处理的请求数
http_requests_in_progress = Gauge(
    "http_requests_in_progress",
    "Number of HTTP requests in progress",
    ["method", "endpoint"]
)

# ============ 视频处理指标 ============

# 视频处理时间
video_processing_duration_seconds = Histogram(
    "video_processing_duration_seconds",
    "Video processing duration",
    ["status"],
    buckets=(1, 5, 10, 30, 60, 120, 300, 600)
)

# 视频处理总数
video_processing_total = Counter(
    "video_processing_total",
    "Total videos processed",
    ["status"]
)

# 当前正在处理的视频数
videos_in_progress = Gauge(
    "videos_in_progress",
    "Number of videos currently being processed"
)

# ============ 特征提取指标 ============

# 特征提取时间
feature_extraction_duration_seconds = Histogram(
    "feature_extraction_duration_seconds",
    "Feature extraction duration",
    ["feature_type"],
    buckets=(0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0)
)

# 特征提取总数
feature_extraction_total = Counter(
    "feature_extraction_total",
    "Total features extracted",
    ["feature_type", "status"]
)

# ============ 问答生成指标 ============

# 问答生成时间
qa_generation_duration_seconds = Histogram(
    "qa_generation_duration_seconds",
    "QA generation duration",
    buckets=(0.5, 1.0, 2.0, 5.0, 10.0, 30.0)
)

# 问答请求总数
qa_requests_total = Counter(
    "qa_requests_total",
    "Total QA requests",
    ["status"]
)

# 问答置信度分布
qa_confidence_score = Histogram(
    "qa_confidence_score",
    "QA confidence score distribution",
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
)

# ============ 错误指标 ============

# 错误总数
errors_total = Counter(
    "errors_total",
    "Total errors",
    ["error_type", "component"]
)

# ============ 资源使用指标 ============

# 缓存命中率
cache_hits_total = Counter(
    "cache_hits_total",
    "Total cache hits"
)

cache_misses_total = Counter(
    "cache_misses_total",
    "Total cache misses"
)

# 向量数据库查询
vector_db_queries_total = Counter(
    "vector_db_queries_total",
    "Total vector database queries",
    ["status"]
)

vector_db_query_duration_seconds = Histogram(
    "vector_db_query_duration_seconds",
    "Vector database query duration",
    buckets=(0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0)
)


class MetricsMiddleware(BaseHTTPMiddleware):
    """
    Prometheus指标收集中间件
    记录所有HTTP请求的指标
    """
    
    def __init__(self, app: ASGIApp):
        super().__init__(app)
        logger.info("Metrics middleware initialized")
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """
        处理请求并收集指标
        
        Args:
            request: HTTP请求
            call_next: 下一个中间件或路由处理器
            
        Returns:
            HTTP响应
        """
        # 跳过metrics端点本身
        if request.url.path == "/metrics":
            return await call_next(request)
        
        method = request.method
        endpoint = request.url.path
        
        # 增加正在处理的请求数
        http_requests_in_progress.labels(method=method, endpoint=endpoint).inc()
        
        # 记录开始时间
        start_time = time.time()
        
        try:
            # 处理请求
            response = await call_next(request)
            status = response.status_code
            
            # 记录请求
            http_requests_total.labels(
                method=method,
                endpoint=endpoint,
                status=status
            ).inc()
            
            return response
            
        except Exception as e:
            # 记录错误
            logger.error(f"Request failed: {e}")
            http_requests_total.labels(
                method=method,
                endpoint=endpoint,
                status=500
            ).inc()
            raise
            
        finally:
            # 记录请求时间
            duration = time.time() - start_time
            http_request_duration_seconds.labels(
                method=method,
                endpoint=endpoint
            ).observe(duration)
            
            # 减少正在处理的请求数
            http_requests_in_progress.labels(method=method, endpoint=endpoint).dec()


# 便捷函数

def record_video_processing_time(duration: float, status: str = "success") -> None:
    """
    记录视频处理时间
    
    Args:
        duration: 处理时间（秒）
        status: 处理状态（success/failed）
    """
    video_processing_duration_seconds.labels(status=status).observe(duration)
    video_processing_total.labels(status=status).inc()


def record_feature_extraction_time(
    duration: float,
    feature_type: str,
    status: str = "success"
) -> None:
    """
    记录特征提取时间
    
    Args:
        duration: 提取时间（秒）
        feature_type: 特征类型（visual/audio/text/multimodal）
        status: 提取状态（success/failed）
    """
    feature_extraction_duration_seconds.labels(feature_type=feature_type).observe(duration)
    feature_extraction_total.labels(feature_type=feature_type, status=status).inc()


def record_qa_generation_time(
    duration: float,
    confidence: float,
    status: str = "success"
) -> None:
    """
    记录问答生成时间
    
    Args:
        duration: 生成时间（秒）
        confidence: 置信度分数
        status: 生成状态（success/failed）
    """
    qa_generation_duration_seconds.observe(duration)
    qa_requests_total.labels(status=status).inc()
    qa_confidence_score.observe(confidence)


def increment_error_counter(error_type: str, component: str) -> None:
    """
    增加错误计数
    
    Args:
        error_type: 错误类型
        component: 组件名称
    """
    errors_total.labels(error_type=error_type, component=component).inc()


def record_cache_hit() -> None:
    """记录缓存命中"""
    cache_hits_total.inc()


def record_cache_miss() -> None:
    """记录缓存未命中"""
    cache_misses_total.inc()


def record_vector_db_query(duration: float, status: str = "success") -> None:
    """
    记录向量数据库查询
    
    Args:
        duration: 查询时间（秒）
        status: 查询状态（success/failed）
    """
    vector_db_query_duration_seconds.observe(duration)
    vector_db_queries_total.labels(status=status).inc()


def get_metrics() -> bytes:
    """
    获取Prometheus格式的指标数据
    
    Returns:
        指标数据（bytes）
    """
    return generate_latest()


# 导出中间件
metrics_middleware = MetricsMiddleware
