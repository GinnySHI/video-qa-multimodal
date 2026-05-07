"""
FastAPI应用主入口 - Task 12.2, Task 13
配置并发worker、中间件、安全和监控
"""

import asyncio
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import Response, FileResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST

from src.config import settings
from src.api.videos import router as videos_router
from src.api.qa import router as qa_router
from src.api.auth import router as auth_router
from src.middleware.rate_limiter import RateLimiterMiddleware
from src.monitoring.metrics import MetricsMiddleware, get_metrics
from src.monitoring.logging_config import setup_logging
from src.monitoring.alerts import get_system_status

# 配置日志 (Task 13.2 - 需求 17.4)
setup_logging(
    log_level=settings.get("monitoring.log_level", "INFO"),
    log_file=settings.get("monitoring.log_file", "logs/app.log"),
    json_format=True
)

# 创建FastAPI应用 (Task 14.1 - 需求 18.1, 18.2, 18.3, 18.4, 18.5)
app = FastAPI(
    title=settings.get("app.name", "Multimodal Video QA System"),
    version=settings.get("app.version", "1.0.0"),
    description="""
## 多模态视频问答系统 API

智能视频分析平台，能够理解视频的视觉、音频和文本内容，并回答用户关于视频内容的自然语言问题。

### 主要功能

* **视频上传**: 支持 MP4、AVI、MOV、MKV 格式，最大 2GB
* **视频处理**: 自动提取视频帧、音频和字幕
* **多模态特征提取**: 使用 CLIP、Whisper、Sentence-BERT 提取特征
* **智能问答**: 基于多模态大模型生成准确答案
* **高性能检索**: 支持 100 万向量规模，检索延迟 < 100ms

### 工作流程

1. **上传视频** → POST /api/videos/upload
2. **查询状态** → GET /api/videos/{video_id}
3. **提交问题** → POST /api/qa/ask
4. **获取答案** → 返回答案文本、置信度和相关片段

### 错误码说明

| 错误码 | HTTP状态码 | 说明 |
|--------|-----------|------|
| UNSUPPORTED_FORMAT | 400 | 不支持的视频格式 |
| FILE_TOO_LARGE | 400 | 文件大小超过限制 |
| INVALID_QUESTION | 400 | 问题格式无效 |
| VIDEO_NOT_FOUND | 404 | 视频不存在 |
| VIDEO_NOT_READY | 400 | 视频未处理完成 |
| SERVICE_ERROR | 503 | 服务暂时不可用 |
| RATE_LIMIT_EXCEEDED | 429 | 请求频率超限 |

### 性能指标

* 视频处理: 1分钟视频 < 30秒 (GPU)
* 向量检索: < 100ms (100万向量)
* 答案生成: < 5秒 (P95)
* 并发支持: 100+ 问答请求

### 安全特性

* TLS 1.3 加密传输
* JWT 身份认证
* 速率限制保护
* 输入验证和过滤
* 审计日志记录
    """,
    debug=settings.get("app.debug", False),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_tags=[
        {
            "name": "videos",
            "description": "视频上传和管理操作。支持上传、查询状态和删除视频。",
        },
        {
            "name": "qa",
            "description": "问答操作。基于视频内容回答用户问题。",
        },
        {
            "name": "system",
            "description": "系统监控和健康检查。",
        },
    ],
)

# 配置CORS
if settings.get("security.enable_cors", True):
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.get("security.allowed_origins", ["*"]),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# 添加Prometheus指标中间件 (Task 13.2 - 需求 17.1, 17.2)
app.add_middleware(MetricsMiddleware)

# 添加速率限制中间件 (Task 12.2 - 需求 16.5)
app.add_middleware(
    RateLimiterMiddleware,
    requests_per_minute=60,
    requests_per_hour=1000,
)

# 注册路由
app.include_router(videos_router)
app.include_router(qa_router)
app.include_router(auth_router)


@app.on_event("startup")
async def on_startup():
    """应用启动时自动创建新表、补齐数据库列（幂等）。"""
    try:
        from src.database.init_db import init_db
        init_db()
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f"DB init check failed (non-fatal): {e}")


@app.get(
    "/",
    include_in_schema=False,
)
async def root():
    """返回前端页面，若不存在则返回 API 基本信息"""
    from pathlib import Path
    index = Path(__file__).parent.parent / "web" / "index.html"
    if index.exists():
        return FileResponse(str(index), media_type="text/html")
    return {
        "status": "ok",
        "service": settings.get("app.name"),
        "version": settings.get("app.version"),
        "docs_url": "/docs",
        "api_version": "v1"
    }


@app.get(
    "/api",
    tags=["system"],
    summary="API信息",
    description="返回API基本信息和版本号",
)
async def api_info():
    return {
        "status": "ok",
        "service": settings.get("app.name"),
        "version": settings.get("app.version"),
        "docs_url": "/docs",
        "api_version": "v1"
    }


@app.get(
    "/health",
    tags=["system"],
    summary="健康检查",
    description="检查服务是否正常运行",
    response_description="健康状态"
)
async def health_check():
    """
    健康检查端点
    
    用于负载均衡器和监控系统检查服务健康状态。
    
    **返回值:**
    - `status`: "healthy" 表示服务正常
    
    **示例响应:**
    ```json
    {
        "status": "healthy",
        "timestamp": "2024-01-01T12:00:00Z"
    }
    ```
    """
    from datetime import datetime
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }


@app.get(
    "/metrics",
    tags=["system"],
    summary="Prometheus指标",
    description="导出Prometheus格式的系统指标",
    response_description="Prometheus指标数据"
)
async def metrics():
    """
    Prometheus指标端点 (Task 13.2 - 需求 17.1)
    
    导出以下指标:
    - API请求计数和延迟
    - 视频处理性能
    - 向量检索性能
    - 系统资源使用
    - 缓存命中率
    
    **格式:** Prometheus文本格式
    """
    return Response(content=get_metrics(), media_type=CONTENT_TYPE_LATEST)


@app.get(
    "/system/status",
    tags=["system"],
    summary="系统状态",
    description="获取系统资源使用情况和活跃告警",
    response_description="系统状态信息"
)
async def system_status():
    """
    系统状态端点 (Task 13.2 - 需求 17.5)
    
    返回系统资源使用情况和活跃告警。
    
    **返回信息:**
    - CPU使用率
    - 内存使用率
    - 磁盘使用率
    - 活跃告警列表
    
    **示例响应:**
    ```json
    {
        "cpu_percent": 45.2,
        "memory_percent": 62.8,
        "disk_percent": 38.5,
        "active_alerts": []
    }
    ```
    """
    return get_system_status()


@app.websocket("/ws/videos/{video_id}/status")
async def video_status_ws(websocket: WebSocket, video_id: str):
    """
    WebSocket 实时推送视频处理进度。
    客户端连接后每 2 秒收到一次状态更新，处理完成或失败后服务端主动关闭连接。
    """
    await websocket.accept()
    from src.database.connection import SessionLocal
    from src.database.crud import VideoCRUD
    from src.database.models import VideoStatus

    db = SessionLocal()
    try:
        while True:
            try:
                from uuid import UUID
                video = VideoCRUD.get_by_id(db, UUID(video_id))
            except Exception:
                await websocket.send_json({"error": "invalid_video_id"})
                break

            if not video:
                await websocket.send_json({"error": "video_not_found"})
                break

            payload = {
                "status": video.status.value,
                "filename": video.filename,
                "duration": video.duration,
                "width": video.width,
                "height": video.height,
                "format": video.format,
                "error_message": video.error_message,
                "summary": video.summary,
                "suggested_questions": video.suggested_questions,
            }
            await websocket.send_json(payload)

            if video.status in (VideoStatus.READY, VideoStatus.FAILED):
                break

            await asyncio.sleep(2)
    except WebSocketDisconnect:
        pass
    finally:
        db.close()


if __name__ == "__main__":
    import uvicorn
    
    # Task 12.2 - 配置FastAPI并发worker数量 (需求 11.2)
    workers = settings.get("performance.max_concurrent_qa", 100) // 10  # 每个worker处理10个并发
    workers = max(1, min(workers, 8))  # 限制在1-8个worker之间
    
    uvicorn.run(
        "src.main:app",
        host=settings.get("app.host", "0.0.0.0"),
        port=settings.get("app.port", 8000),
        reload=settings.get("app.debug", False),
        workers=workers if not settings.get("app.debug", False) else 1,  # debug模式下只用1个worker
    )
