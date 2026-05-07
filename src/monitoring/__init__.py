"""
监控和日志模块 - Task 13.2
实现Prometheus指标收集和日志记录
"""

from .metrics import (
    metrics_middleware,
    record_video_processing_time,
    record_feature_extraction_time,
    record_qa_generation_time,
    increment_error_counter,
)
from .logging_config import setup_logging, get_logger

__all__ = [
    "metrics_middleware",
    "record_video_processing_time",
    "record_feature_extraction_time",
    "record_qa_generation_time",
    "increment_error_counter",
    "setup_logging",
    "get_logger",
]
