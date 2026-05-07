"""
Celery应用配置 - Task 12.1
实现异步任务队列用于视频处理
"""

import logging
from pathlib import Path
from dotenv import load_dotenv

# 加载项目根目录的 .env，使 GLM_API_KEY 等变量在 worker 进程中可用
load_dotenv(Path(__file__).parent.parent / ".env")

from celery import Celery
from src.config import settings

logger = logging.getLogger(__name__)

# 创建Celery应用实例
celery_app = Celery(
    "video_qa_tasks",
    broker=settings.get("celery.broker_url", "redis://localhost:6379/0"),
    backend=settings.get("celery.result_backend", "redis://localhost:6379/0"),
)

# Celery配置
celery_app.conf.update(
    task_serializer=settings.get("celery.task_serializer", "json"),
    result_serializer=settings.get("celery.result_serializer", "json"),
    accept_content=settings.get("celery.accept_content", ["json"]),
    timezone=settings.get("celery.timezone", "Asia/Shanghai"),
    enable_utc=settings.get("celery.enable_utc", True),
    
    # 任务路由配置
    task_routes={
        "src.tasks.video_tasks.process_video_task": {"queue": "video_processing"},
        "src.tasks.video_tasks.extract_features_task": {"queue": "feature_extraction"},
    },
    
    # 任务优先级配置 (0-9, 9最高)
    task_default_priority=5,
    
    # Windows 兼容：billiard spawn 模式下子进程不继承任务注册表，使用 solo pool 在主进程中执行任务
    worker_pool="solo",

    # 并发配置
    worker_prefetch_multiplier=1,  # 每个worker一次只取一个任务
    worker_max_tasks_per_child=100,  # 每个worker处理100个任务后重启
    
    # 任务超时配置
    task_soft_time_limit=1800,  # 30分钟软超时
    task_time_limit=2400,  # 40分钟硬超时
    
    # 结果过期时间
    result_expires=3600,  # 1小时后过期

    # 任务跟踪
    task_track_started=True,
    task_send_sent_event=True,

    include=["src.tasks.video_tasks"],
)

logger.info("Celery app initialized")

# 显式导入任务模块，确保任务在 app 创建时即被注册到 registry
import src.tasks.video_tasks  # noqa: E402, F401
