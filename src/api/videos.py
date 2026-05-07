"""
��Ƶ�ϴ��͹���API�˵�
"""

import os
import logging
from pathlib import Path
from uuid import UUID

from typing import List, Optional
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, status, Query
from sqlalchemy.orm import Session

from src.database.connection import get_db
from src.database.crud import VideoCRUD
from src.database.models import VideoStatus
from src.utils.validators import validate_video_format, validate_file_size
from src.config import settings
from .schemas import VideoUploadResponse, VideoStatusResponse, ErrorResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/videos", tags=["videos"])

_cfg = settings.get("video.supported_formats", [])
SUPPORTED_FORMATS = list(set(_cfg + ["mp4", "avi", "mov", "mkv", "ts", "m2ts"]))
MAX_FILE_SIZE_GB = settings.get("video.max_file_size_gb", 2)

MIME_TYPE_MAPPING = {
    "mp4": ["video/mp4", "application/mp4", "application/octet-stream"],
    "avi": ["video/x-msvideo", "video/avi"],
    "mov": ["video/quicktime"],
    "mkv": ["video/x-matroska", "video/mkv"],
}


def validate_mime_type(filename: str, content_type: str) -> bool:
    file_ext = Path(filename).suffix.lower().lstrip('.')
    if file_ext in ("ts", "m2ts"):
        return True
    if file_ext not in MIME_TYPE_MAPPING:
        return False
    return content_type.lower() in [m.lower() for m in MIME_TYPE_MAPPING[file_ext]]


def ensure_storage_directory() -> Path:
    storage_dir = Path(settings.get("video.storage_dir", "./data/videos"))
    storage_dir.mkdir(parents=True, exist_ok=True)
    return storage_dir


@router.get("/", response_model=List[VideoStatusResponse], summary="获取视频列表")
async def list_videos(
    skip: int = Query(0, ge=0, description="跳过条数"),
    limit: int = Query(20, ge=1, le=500, description="返回条数"),
    status_filter: Optional[str] = Query(None, alias="status", description="状态过滤: uploading/processing/ready/failed"),
    db: Session = Depends(get_db),
) -> List[VideoStatusResponse]:
    """返回所有视频列表，支持分页与状态过滤，按上传时间倒序排列。"""
    try:
        video_status = VideoStatus(status_filter) if status_filter else None
    except ValueError:
        raise HTTPException(status_code=400, detail={"error": "INVALID_STATUS", "message": f"无效状态值: {status_filter}"})

    videos = VideoCRUD.get_all(db, skip=skip, limit=limit, status=video_status)
    total = VideoCRUD.count(db, status=video_status)

    return [
        VideoStatusResponse(
            video_id=v.id, filename=v.filename, status=v.status.value,
            duration=v.duration, width=v.width, height=v.height,
            format=v.format, error_message=v.error_message,
            upload_time=v.upload_time, updated_at=v.updated_at,
            summary=v.summary, suggested_questions=v.suggested_questions,
        )
        for v in videos
    ]


@router.post("/upload", response_model=VideoUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_video(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
) -> VideoUploadResponse:
    if not validate_video_format(file.filename, SUPPORTED_FORMATS):
        raise HTTPException(status_code=400, detail={"error": "UNSUPPORTED_FORMAT", "message": "Unsupported format"})

    if not validate_mime_type(file.filename, file.content_type):
        raise HTTPException(status_code=400, detail={"error": "INVALID_MIME_TYPE", "message": "MIME type mismatch"})

    try:
        file_content = await file.read()
        file_size = len(file_content)

        if not validate_file_size(file_size, MAX_FILE_SIZE_GB):
            raise HTTPException(status_code=400, detail={"error": "FILE_TOO_LARGE", "message": "File too large"})

        video = VideoCRUD.create(db=db, filename=file.filename, status=VideoStatus.UPLOADING)

        storage_dir = ensure_storage_directory()
        file_ext = Path(file.filename).suffix
        storage_path = storage_dir / f"{video.id}{file_ext}"

        try:
            with open(storage_path, "wb") as f:
                f.write(file_content)
        except Exception as e:
            VideoCRUD.delete(db, video.id)
            raise HTTPException(status_code=500, detail={"error": "FILE_SAVE_ERROR", "message": str(e)})

        # Trigger Celery task
        try:
            from src.tasks.video_tasks import process_video_task
            task = process_video_task.delay(str(video.id), str(storage_path))
            logger.info(f"process_video_task submitted: video_id={video.id}, task_id={task.id}")
            VideoCRUD.update_status(db, video.id, VideoStatus.PROCESSING)
        except Exception as e:
            logger.warning(f"Failed to submit Celery task: {e}")

        return VideoUploadResponse(
            video_id=video.id,
            filename=video.filename,
            status=video.status.value,
            upload_time=video.upload_time,
            message="Video uploaded successfully, processing started"
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail={"error": "INTERNAL_ERROR", "message": str(e)})


@router.get("/{video_id}", response_model=VideoStatusResponse)
async def get_video_status(video_id: UUID, db: Session = Depends(get_db)) -> VideoStatusResponse:
    video = VideoCRUD.get_by_id(db, video_id)
    if not video:
        raise HTTPException(status_code=404, detail={"error": "VIDEO_NOT_FOUND", "message": f"Video {video_id} not found"})
    return VideoStatusResponse(
        video_id=video.id, filename=video.filename, status=video.status.value,
        duration=video.duration, width=video.width, height=video.height,
        format=video.format, error_message=video.error_message,
        upload_time=video.upload_time, updated_at=video.updated_at,
        summary=video.summary, suggested_questions=video.suggested_questions,
    )


@router.delete("/{video_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_video(video_id: UUID, db: Session = Depends(get_db)) -> None:
    video = VideoCRUD.get_by_id(db, video_id)
    if not video:
        raise HTTPException(status_code=404, detail={"error": "VIDEO_NOT_FOUND", "message": f"Video {video_id} not found"})

    try:
        from src.api.qa import get_qa_module
        qa_module = get_qa_module()
        qa_module.invalidate_video_cache(video_id)
    except Exception as e:
        logger.warning(f"Cache invalidation failed: {e}")

    storage_dir = Path(settings.get("video.storage_dir", "./data/videos"))
    storage_path = storage_dir / f"{video.id}{Path(video.filename).suffix}"
    if storage_path.exists():
        try:
            storage_path.unlink()
        except Exception as e:
            logger.warning(f"Failed to delete file: {e}")

    VideoCRUD.delete(db, video_id)


# ─── Feature 4: 视频文件 Serve（供 <video> 标签播放） ────────────────────────────

@router.get("/{video_id}/stream", summary="流式提供视频文件（用于内嵌播放器）")
async def stream_video(video_id: UUID, db: Session = Depends(get_db)):
    """
    返回视频文件，支持 HTTP Range 请求（浏览器 <video> 标签需要）。
    FileResponse 会自动处理 Range 头，支持拖拽进度条。
    """
    from fastapi.responses import FileResponse
    video = VideoCRUD.get_by_id(db, video_id)
    if not video:
        raise HTTPException(status_code=404, detail={"error": "VIDEO_NOT_FOUND"})

    storage_dir = Path(settings.get("video.storage_dir", "./data/videos"))
    ext = Path(video.filename).suffix
    video_path = storage_dir / f"{video.id}{ext}"
    if not video_path.exists():
        raise HTTPException(status_code=404, detail={"error": "FILE_NOT_FOUND"})

    mime_map = {".mp4": "video/mp4", ".avi": "video/x-msvideo",
                ".mov": "video/quicktime", ".mkv": "video/x-matroska",
                ".ts": "video/mp2t", ".m2ts": "video/mp2t"}
    media_type = mime_map.get(ext.lower(), "video/mp4")
    return FileResponse(
        path=str(video_path),
        media_type=media_type,
        filename=video.filename,
        headers={"Accept-Ranges": "bytes"},
    )


# ─── Feature: 视频缩略图截帧 ────────────────────────────────────────────────────

@router.get("/{video_id}/thumbnail", summary="截取视频指定时间的缩略图")
async def get_video_thumbnail(
    video_id: UUID,
    t: float = Query(0.0, ge=0.0, description="时间戳（秒）"),
    db: Session = Depends(get_db),
):
    """用 ffmpeg 实时截取视频第 t 秒的帧，返回 JPEG 图片。浏览器可缓存。"""
    import subprocess
    from fastapi.responses import Response as RawResponse

    video = VideoCRUD.get_by_id(db, video_id)
    if not video:
        raise HTTPException(status_code=404, detail={"error": "VIDEO_NOT_FOUND"})

    storage_dir = Path(settings.get("video.storage_dir", "./data/videos"))
    ext = Path(video.filename).suffix
    video_path = storage_dir / f"{video.id}{ext}"
    if not video_path.exists():
        raise HTTPException(status_code=404, detail={"error": "FILE_NOT_FOUND"})

    try:
        cmd = [
            "ffmpeg",
            "-ss", str(t),
            "-i", str(video_path),
            "-vframes", "1",
            "-vf", "scale=320:-1",
            "-f", "image2",
            "-vcodec", "mjpeg",
            "pipe:1",
            "-loglevel", "quiet",
        ]
        result = subprocess.run(cmd, capture_output=True, timeout=15)
        if result.returncode != 0 or not result.stdout:
            raise HTTPException(status_code=500, detail={"error": "THUMBNAIL_FAILED"})
        return RawResponse(
            content=result.stdout,
            media_type="image/jpeg",
            headers={"Cache-Control": "public, max-age=86400"},
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=500, detail={"error": "THUMBNAIL_TIMEOUT"})