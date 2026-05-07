#!/usr/bin/env python
"""
Celery Worker启动脚本 - Task 12.1

启动Celery worker处理异步任务

使用方法:
    python celery_worker.py

或使用Celery命令:
    celery -A src.celery_app worker --loglevel=info --concurrency=10 -Q video_processing,feature_extraction
"""

import logging
from src.celery_app import celery_app

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

if __name__ == "__main__":
    logger.info("Starting Celery worker...")
    
    # 启动worker
    # --concurrency: 并发worker数量 (需求 11.1 - 支持10个视频并发处理)
    # --loglevel: 日志级别
    # -Q: 监听的队列
    celery_app.worker_main([
        'worker',
        '--loglevel=info',
        '--concurrency=10',
        '-Q', 'video_processing,feature_extraction',
        '--max-tasks-per-child=100',
    ])
