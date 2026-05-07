"""
问答API端点 - Task 8.8
"""

import logging
import os    
import time
from uuid import UUID

from fastapi import APIRouter, HTTPException, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.database.connection import get_db
from src.database.crud import QuestionCRUD, AnswerCRUD, VideoCRUD
from src.models.question import Answer as AnswerModel, VideoSegment
from src.qa_module.qa_processor import QuestionAnsweringModule
from src.vector_db.database import VectorDatabase
from src.cache import RedisCache
from src.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/qa", tags=["qa"])


# 请求和响应模型
class ConversationTurn(BaseModel):
    """对话历史中的一轮问答"""
    question: str
    answer: str


class QuestionRequest(BaseModel):
    """问答请求"""

    video_id: UUID = Field(..., description="视频ID")
    question: str = Field(..., min_length=10, max_length=500, description="问题文本")
    language: str = Field(default="zh", description="语言代码 (zh/en)")
    conversation_history: list[ConversationTurn] = Field(
        default_factory=list,
        max_length=5,
        description="最近的对话历史（最多5轮），用于多轮对话上下文"
    )
    segment_start: float | None = Field(default=None, ge=0, description="片段问答：起始秒")
    segment_end: float | None = Field(default=None, ge=0, description="片段问答：结束秒")

    class Config:
        json_schema_extra = {
            "example": {
                "video_id": "550e8400-e29b-41d4-a716-446655440000",
                "question": "那他后来去了哪里？",
                "language": "zh",
                "conversation_history": [
                    {"question": "视频中的主角在做什么？", "answer": "主角正在公园里跑步"}
                ],
            }
        }


class VideoSegmentResponse(BaseModel):
    """视频片段响应"""

    video_id: UUID
    start_time: float
    end_time: float
    transcript: str | None
    relevance_score: float


class AnswerResponse(BaseModel):
    """问答响应"""

    answer_id: str | None = Field(default=None, description="答案记录ID（用于点赞/踩）")
    answer: str = Field(..., description="答案文本")
    confidence: float = Field(..., ge=0, le=1, description="置信度分数")
    relevant_segments: list[VideoSegmentResponse] = Field(
        default_factory=list, description="相关片段列表"
    )
    keyframes: list[str] = Field(
        default_factory=list, description="关键帧缩略图（base64 JPEG）"
    )
    reasoning: str | None = Field(default=None, description="推理过程")
    processing_time: float = Field(..., description="处理时间（秒）")

    class Config:
        json_schema_extra = {
            "example": {
                "answer": "主角正在公园里跑步",
                "confidence": 0.85,
                "relevant_segments": [
                    {
                        "video_id": "550e8400-e29b-41d4-a716-446655440000",
                        "start_time": 10.0,
                        "end_time": 14.0,
                        "transcript": "主角在公园里跑步",
                        "relevance_score": 0.9,
                    }
                ],
                "reasoning": "Based on 2 relevant video segments.",
                "processing_time": 1.23,
            }
        }


class ErrorResponse(BaseModel):
    """错误响应"""

    error: str = Field(..., description="错误类型")
    message: str = Field(..., description="错误消息")
    details: dict | None = Field(default=None, description="详细信息")


# 全局QA模块实例（延迟初始化）
_qa_module: QuestionAnsweringModule | None = None


def get_qa_module() -> QuestionAnsweringModule:
    """
    获取QA模块实例（单例模式）

    Returns:
        QuestionAnsweringModule实例
    """
    global _qa_module

    if _qa_module is None:
        logger.info("Initializing QuestionAnsweringModule")

        # 初始化向量数据库（维度与extract_features_task保持一致，用CLIP维度512）
        vector_db_dimension = settings.get("models.clip.embedding_dim", 512)
        vector_db_path = settings.get("vector_db.storage_path", "data/vector_db")

        vector_db = VectorDatabase(
            dimension=vector_db_dimension, index_type="flat", index_path=vector_db_path
        )

        # 初始化Redis缓存 (Task 11.1)
        cache = None
        try:
            redis_host = settings.get("redis.host", "localhost")
            redis_port = settings.get("redis.port", 6379)
            redis_db = settings.get("redis.db", 0)
            redis_password = settings.get("redis.password", None)
            cache_ttl = settings.get("redis.cache_ttl_seconds", 3600)
            
            cache = RedisCache(
                host=redis_host,
                port=redis_port,
                db=redis_db,
                password=redis_password if redis_password else None,
                default_ttl=cache_ttl,
            )
            logger.info("Redis cache initialized successfully")
        except Exception as e:
            logger.warning(f"Failed to initialize Redis cache: {e}")
            logger.warning("QA module will run without caching")

        # 初始化QA模块
        clip_model_name = settings.get(
            "models.clip.model_name",
            "openai/clip-vit-base-patch32",
        )
        device = settings.get("models.clip.device", os.environ.get("MODEL_DEVICE", "cpu"))

        # 读取LLM配置
        llm_api_key = os.environ.get("GLM_API_KEY") or os.environ.get("LLM_API_KEY") or os.environ.get("GEMINI_API_KEY")
        llm_model_name = os.environ.get("LLM_MODEL_NAME", "glm-4v-flash")
        llm_service_type = os.environ.get("LLM_SERVICE_TYPE", "glm")

        _qa_module = QuestionAnsweringModule(
            vector_db=vector_db,
            cache=cache,
            clip_model_name=clip_model_name,
            device=device,
            enable_cache=cache is not None,
            llm_service_type=llm_service_type,
            llm_api_key=llm_api_key,
            llm_model_name=llm_model_name,
        )

        logger.info("QuestionAnsweringModule initialized successfully")

    return _qa_module


@router.post(
    "/ask",
    response_model=AnswerResponse,
    status_code=status.HTTP_200_OK,
    summary="提交问题并获取答案",
    description="根据视频内容回答用户问题",
    responses={
        200: {"description": "成功生成答案"},
        400: {"description": "请求错误（问题格式无效）", "model": ErrorResponse},
        404: {"description": "视频不存在", "model": ErrorResponse},
        503: {"description": "服务暂时不可用", "model": ErrorResponse},
    },
)
async def ask_question(
    request: QuestionRequest, db: Session = Depends(get_db)
) -> AnswerResponse:
    """
    问答API端点 (任务 8.8, Task 12.2)

    接受videoId和question参数，返回答案文本、置信度和相关片段信息
    
    实现并发控制 (需求 11.2, 11.4)

    Args:
        request: 问答请求
        db: 数据库会话

    Returns:
        AnswerResponse: 包含答案和相关信息的响应

    Raises:
        HTTPException: 处理失败时抛出
    """
    # 应用并发限制 (Task 12.2 - 需求 11.2)
    from src.middleware.concurrency import get_qa_concurrency_limiter
    
    max_concurrent_qa = settings.get("performance.max_concurrent_qa", 100)
    concurrency_limiter = get_qa_concurrency_limiter(max_concurrent_qa)
    
    async with concurrency_limiter:
        start_time = time.time()

        try:
            # 获取QA模块实例
            qa_module = get_qa_module()

            # 处理问答
            logger.info(
                f"Processing question for video {request.video_id}: {request.question[:50]}..."
            )

            # 多轮对话：将历史上下文拼接到问题前
            question_text = request.question
            if request.conversation_history:
                history_lines = []
                for turn in request.conversation_history[-3:]:  # 最多保留最近 3 轮
                    history_lines.append(f"用户: {turn.question}")
                    history_lines.append(f"助手: {turn.answer}")
                history_ctx = "\n".join(history_lines)
                question_text = (
                    f"【对话历史】\n{history_ctx}\n\n"
                    f"【当前问题】{request.question}"
                )

            answer = qa_module.answer_question(
                question=question_text,
                video_id=request.video_id,
                db_session=db,
                language=request.language,
                segment_start=request.segment_start,
                segment_end=request.segment_end,
            )

            # 计算处理时间
            processing_time = time.time() - start_time

            # 检查性能目标（P95 < 5秒）
            if processing_time > 5.0:
                logger.warning(
                    f"Processing time {processing_time:.2f}s exceeds target of 5s"
                )

            # 转换片段为响应格式
            segment_responses = [
                VideoSegmentResponse(
                    video_id=seg.video_id,
                    start_time=seg.start_time,
                    end_time=seg.end_time,
                    transcript=seg.transcript,
                    relevance_score=seg.relevance_score,
                )
                for seg in answer.relevant_segments
            ]

            # 将问题和答案持久化到数据库
            answer_id = None
            try:
                q_record = QuestionCRUD.create(
                    db=db,
                    video_id=request.video_id,
                    text=request.question,
                    language=request.language,
                )
                a_record = AnswerCRUD.create(
                    db=db,
                    question_id=q_record.id,
                    text=answer.text,
                    confidence=answer.confidence,
                    relevant_segments=[
                        {
                            "video_id": str(seg.video_id),
                            "start_time": seg.start_time,
                            "end_time": seg.end_time,
                            "transcript": seg.transcript,
                            "relevance_score": seg.relevance_score,
                        }
                        for seg in answer.relevant_segments
                    ],
                    reasoning=answer.reasoning,
                )
                answer_id = str(a_record.id)
            except Exception as db_err:
                logger.warning(f"Failed to persist Q&A to database: {db_err}")

            # 关键帧提取：从存储的视频文件中按时间戳截图
            keyframes = _extract_keyframes(
                video_id=request.video_id,
                segments=answer.relevant_segments,
                db=db,
            )

            # 构建响应
            response = AnswerResponse(
                answer_id=answer_id,
                answer=answer.text,
                confidence=answer.confidence,
                relevant_segments=segment_responses,
                keyframes=keyframes,
                reasoning=answer.reasoning,
                processing_time=processing_time,
            )

            logger.info(
                f"Question answered successfully in {processing_time:.2f}s "
                f"with confidence {answer.confidence:.2f}"
            )

            return response

        except ValueError as e:
            # 问题验证失败
            logger.warning(f"Question validation failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": "INVALID_QUESTION",
                    "message": str(e),
                    "details": {"question": request.question},
                },
            )

        except RuntimeError as e:
            # 视频不存在或未就绪
            error_message = str(e)
            if "不存在" in error_message or "not found" in error_message.lower():
                logger.warning(f"Video not found: {request.video_id}")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "error": "VIDEO_NOT_FOUND",
                        "message": error_message,
                        "details": {"video_id": str(request.video_id)},
                    },
                )
            else:
                logger.warning(f"Video not ready: {error_message}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "error": "VIDEO_NOT_READY",
                        "message": error_message,
                        "details": {"video_id": str(request.video_id)},
                    },
                )

        except Exception as e:
            # 其他未预期的错误
            logger.error(f"Unexpected error in ask_question: {e}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "error": "SERVICE_ERROR",
                    "message": "问答服务暂时不可用，请稍后重试",
                    "details": {"reason": str(e)},
                },
            )


def _extract_keyframes(video_id: UUID, segments: list, db) -> list[str]:
    """
    从存储的视频文件中按相关片段时间戳截取缩略图，返回 base64 JPEG 列表。
    优先使用 ffmpeg，若失败则回退到 OpenCV（非致命）。
    """
    try:
        import base64, subprocess, tempfile
        from pathlib import Path
        from src.config import settings

        video = VideoCRUD.get_by_id(db, video_id)
        if not video:
            return []

        storage_dir = Path(settings.get("video.storage_dir", "./data/videos"))
        ext = Path(video.filename).suffix
        video_path = storage_dir / f"{video.id}{ext}"
        if not video_path.exists():
            logger.warning(f"Keyframe: video file not found at {video_path}")
            return []

        results = []
        timestamps = [getattr(seg, "start_time", None) for seg in segments[:3]]
        timestamps = [ts for ts in timestamps if ts is not None]

        for ts in timestamps:
            try:
                # Use ffmpeg to extract a single frame at the timestamp
                cmd = [
                    "ffmpeg", "-ss", str(ts), "-i", str(video_path),
                    "-vframes", "1", "-vf", "scale=320:-2",
                    "-f", "image2pipe", "-vcodec", "mjpeg",
                    "-loglevel", "quiet", "-"
                ]
                proc = subprocess.run(cmd, capture_output=True, timeout=10)
                if proc.returncode == 0 and proc.stdout:
                    results.append(base64.b64encode(proc.stdout).decode())
                    continue
            except Exception:
                pass

            # Fallback: OpenCV
            try:
                import cv2
                cap = cv2.VideoCapture(str(video_path))
                fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(ts * fps))
                ret, frame = cap.read()
                cap.release()
                if ret:
                    h, w = frame.shape[:2]
                    scale = min(320 / w, 180 / h)
                    thumb = cv2.resize(frame, (int(w * scale), int(h * scale)))
                    _, buf = cv2.imencode(".jpg", thumb, [cv2.IMWRITE_JPEG_QUALITY, 55])
                    results.append(base64.b64encode(buf).decode())
            except Exception:
                pass

        return results
    except Exception as e:
        logger.debug(f"Keyframe extraction skipped: {e}")
        return []


def _sample_video_frames(video_id: UUID, db, n: int = 3) -> list[str]:
    """均匀采样 n 帧，用于无向量库片段时的兜底。"""
    try:
        import base64, subprocess
        from pathlib import Path
        from src.config import settings

        video = VideoCRUD.get_by_id(db, video_id)
        if not video or not video.duration:
            return []

        storage_dir = Path(settings.get("video.storage_dir", "./data/videos"))
        ext = Path(video.filename).suffix
        video_path = storage_dir / f"{video.id}{ext}"
        if not video_path.exists():
            return []

        duration = float(video.duration)
        # 均匀取 n 个时间点，避开片头片尾 10%
        margin = duration * 0.1
        step = (duration - 2 * margin) / max(n - 1, 1)
        timestamps = [margin + step * i for i in range(n)]

        results = []
        for ts in timestamps:
            try:
                cmd = ["ffmpeg", "-ss", str(ts), "-i", str(video_path),
                       "-vframes", "1", "-vf", "scale=320:-2",
                       "-f", "image2pipe", "-vcodec", "mjpeg",
                       "-loglevel", "quiet", "-"]
                proc = subprocess.run(cmd, capture_output=True, timeout=10)
                if proc.returncode == 0 and proc.stdout:
                    results.append(base64.b64encode(proc.stdout).decode())
            except Exception:
                pass
        return results
    except Exception:
        return []


@router.get(
    "/history/{video_id}",
    status_code=status.HTTP_200_OK,
    summary="获取视频问答历史",
    description="返回指定视频的所有历史问答记录，按时间倒序排列",
)
async def get_qa_history(
    video_id: UUID,
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
) -> list:
    """获取指定视频的问答历史记录（从数据库读取，跨会话持久）。"""
    video = VideoCRUD.get_by_id(db, video_id)
    if not video:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "VIDEO_NOT_FOUND", "message": f"视频 {video_id} 不存在"},
        )

    questions = QuestionCRUD.get_by_video(db, video_id, skip=skip, limit=limit)
    result = []
    for q in questions:
        answers = AnswerCRUD.get_by_question(db, q.id)
        ans = answers[0] if answers else None
        result.append({
            "question_id": str(q.id),
            "question": q.text,
            "language": q.language,
            "timestamp": q.timestamp.isoformat(),
            "answer": ans.text if ans else None,
            "confidence": ans.confidence if ans else None,
            "relevant_segments": ans.relevant_segments if ans else [],
            "reasoning": ans.reasoning if ans else None,
        })
    return result


@router.get(
    "/suggestions/{video_id}",
    status_code=status.HTTP_200_OK,
    summary="获取推荐问题",
    description="返回 LLM 为该视频自动生成的推荐问题列表",
)
async def get_suggestions(video_id: UUID, db: Session = Depends(get_db)) -> dict:
    """从数据库读取视频处理后自动生成的推荐问题。"""
    video = VideoCRUD.get_by_id(db, video_id)
    if not video:
        raise HTTPException(status_code=404, detail={"error": "VIDEO_NOT_FOUND"})
    return {
        "video_id": str(video_id),
        "suggested_questions": video.suggested_questions or [],
        "summary": video.summary,
    }


@router.get(
    "/export/{video_id}",
    status_code=status.HTTP_200_OK,
    summary="导出问答报告",
    description="将该视频的所有问答记录导出为 JSON 或 HTML 格式",
)
async def export_report(
    video_id: UUID,
    fmt: str = "json",
    db: Session = Depends(get_db),
):
    """
    导出问答报告。
    - `fmt=json`  → 返回结构化 JSON 文件（默认）
    - `fmt=html`  → 返回可打印的 HTML 报告
    """
    from fastapi.responses import JSONResponse, HTMLResponse
    from datetime import datetime as dt

    video = VideoCRUD.get_by_id(db, video_id)
    if not video:
        raise HTTPException(status_code=404, detail={"error": "VIDEO_NOT_FOUND"})

    questions = QuestionCRUD.get_by_video(db, video_id, limit=500)
    qa_list = []
    for q in reversed(questions):
        answers = AnswerCRUD.get_by_question(db, q.id)
        ans = answers[0] if answers else None
        qa_list.append({
            "question": q.text,
            "language": q.language,
            "timestamp": q.timestamp.isoformat(),
            "answer": ans.text if ans else None,
            "confidence": round(ans.confidence, 4) if ans else None,
            "relevant_segments": ans.relevant_segments if ans else [],
            "reasoning": ans.reasoning if ans else None,
        })

    if fmt == "html":
        rows = ""
        for i, item in enumerate(qa_list, 1):
            conf_pct = f"{round(item['confidence']*100)}%" if item['confidence'] else "-"
            rows += f"""
            <div class="qa-item">
              <div class="q"><span class="num">Q{i}</span>{item['question']}</div>
              <div class="a">{item['answer'] or '<em>暂无回答</em>'}</div>
              <div class="meta">置信度: {conf_pct} &nbsp;|&nbsp; 时间: {item['timestamp'][:19].replace('T',' ')}</div>
            </div>"""
        html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8">
<title>问答报告 - {video.filename}</title>
<style>
  body{{font-family:system-ui,sans-serif;max-width:860px;margin:40px auto;color:#1e293b;line-height:1.7;padding:0 20px}}
  h1{{font-size:22px;border-bottom:2px solid #6366f1;padding-bottom:8px;color:#4f46e5}}
  .meta-box{{background:#f8faff;border:1px solid #e0e7ff;border-radius:8px;padding:14px 18px;margin:16px 0;font-size:14px;color:#475569}}
  .summary{{background:#f0fdf4;border-left:3px solid #10b981;padding:12px 16px;border-radius:0 8px 8px 0;margin:16px 0;font-size:14px;color:#065f46}}
  .qa-item{{border:1px solid #e2e8f0;border-radius:10px;padding:16px 20px;margin:12px 0}}
  .q{{font-weight:600;color:#1e1f2e;margin-bottom:8px}}.q .num{{color:#6366f1;margin-right:8px}}
  .a{{color:#334155;margin-bottom:6px;padding-left:12px;border-left:2px solid #e2e8f0}}
  .meta{{font-size:12px;color:#94a3b8}}
</style></head><body>
<h1>📋 多模态视频问答报告</h1>
<div class="meta-box">
  <b>视频文件：</b>{video.filename}<br>
  <b>时长：</b>{f"{int((video.duration or 0)//60)}:{int((video.duration or 0)%60):02d}" if video.duration else "-"} &nbsp;
  <b>分辨率：</b>{f"{video.width}×{video.height}" if video.width else "-"} &nbsp;
  <b>导出时间：</b>{dt.utcnow().strftime('%Y-%m-%d %H:%M')} UTC
</div>
{"<div class='summary'><b>📝 视频摘要：</b><br>" + video.summary + "</div>" if video.summary else ""}
<h2 style="font-size:16px;color:#475569">共 {len(qa_list)} 条问答记录</h2>
{rows}
</body></html>"""
        from fastapi.responses import Response as FR
        return FR(content=html, media_type="text/html",
                  headers={"Content-Disposition": f'attachment; filename="report_{video.id[:8]}.html"'})

    # JSON 格式
    payload = {
        "video_id": str(video_id),
        "filename": video.filename,
        "duration": video.duration,
        "summary": video.summary,
        "exported_at": dt.utcnow().isoformat() + "Z",
        "qa_count": len(qa_list),
        "qa_list": qa_list,
    }
    from fastapi.responses import Response as FR
    import json
    return FR(
        content=json.dumps(payload, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="report_{video.id[:8]}.json"'},
    )


# ─── Feature 1: 答案点赞/踩 ─────────────────────────────────────────────────

class FeedbackRequest(BaseModel):
    answer_id: str
    feedback: int = Field(..., description="1=点赞，-1=点踩，0=撤销")


@router.post("/feedback", status_code=status.HTTP_200_OK, summary="提交答案反馈（点赞/点踩）")
async def submit_feedback(request: FeedbackRequest, db: Session = Depends(get_db)):
    from src.database.crud import AnswerCRUD
    from uuid import UUID
    try:
        uid = UUID(request.answer_id)
    except ValueError:
        raise HTTPException(status_code=400, detail={"error": "INVALID_ID"})
    ans = AnswerCRUD.set_feedback(db, uid, request.feedback)
    if not ans:
        raise HTTPException(status_code=404, detail={"error": "ANSWER_NOT_FOUND"})
    return {"answer_id": request.answer_id, "feedback": ans.feedback}


# ─── Feature 5: 流式回答（SSE） ────────────────────────────────────────────────

@router.post("/ask/stream", summary="流式问答（SSE）")
async def ask_question_stream(request: QuestionRequest, db: Session = Depends(get_db)):
    """Server-Sent Events 版本的问答接口，逐 token 推送 LLM 输出。"""
    from fastapi.responses import StreamingResponse
    import json as _json

    async def event_generator():
        import asyncio
        try:
            qa_module = get_qa_module()
            question_text = request.question
            if request.conversation_history:
                history_lines = []
                for turn in request.conversation_history[-3:]:
                    history_lines.append(f"用户: {turn.question}")
                    history_lines.append(f"助手: {turn.answer}")
                history_ctx = "\n".join(history_lines)
                question_text = f"【对话历史】\n{history_ctx}\n\n【当前问题】{request.question}"

            # 检索相关片段（非 LLM 部分，快速完成）
            question_vec = qa_module.encode_question(question_text)
            segments = qa_module.retrieve_relevant_segments(
                question_vector=question_vec,
                video_id=request.video_id,
                db_session=db,
            )

            # 构建 prompt
            prompt = qa_module.construct_prompt(question_text, segments, request.language)

            # 提取关键帧
            keyframes = _extract_keyframes(request.video_id, segments[:3], db)

            # 发送元数据（片段、帧）
            meta = {
                "type": "meta",
                "relevant_segments": [
                    {"video_id": str(s.video_id), "start_time": s.start_time,
                     "end_time": s.end_time, "transcript": s.transcript,
                     "relevance_score": s.relevance_score}
                    for s in segments[:5]
                ],
                "keyframes": keyframes,
            }
            yield f"data: {_json.dumps(meta, ensure_ascii=False)}\n\n"

            # 调用 LLM（当前同步服务，在线程池中运行以避免阻塞）
            loop = asyncio.get_event_loop()

            def _call_llm():
                return qa_module.llm_service.generate_answer(prompt, images=keyframes)

            resp = await loop.run_in_executor(None, _call_llm)
            answer_text = resp.answer if resp and resp.answer else "抱歉，无法生成答案。"

            # 模拟流式输出（按句子/词切分，每 50ms 推一段）
            chunk_size = 5
            for i in range(0, len(answer_text), chunk_size):
                chunk = answer_text[i:i + chunk_size]
                yield f"data: {_json.dumps({'type': 'token', 'text': chunk}, ensure_ascii=False)}\n\n"
                await asyncio.sleep(0.04)

            # 持久化
            answer_id = None
            try:
                from src.database.crud import QuestionCRUD, AnswerCRUD as _ACRUD
                q_record = QuestionCRUD.create(db, request.video_id, request.question, request.language)
                a_record = _ACRUD.create(db, q_record.id, answer_text, 0.8,
                                         relevant_segments=[
                                             {"video_id": str(s.video_id), "start_time": s.start_time,
                                              "end_time": s.end_time, "transcript": s.transcript,
                                              "relevance_score": s.relevance_score}
                                             for s in segments
                                         ])
                answer_id = str(a_record.id)
            except Exception:
                pass

            yield f"data: {_json.dumps({'type': 'done', 'answer_id': answer_id}, ensure_ascii=False)}\n\n"

        except Exception as exc:
            yield f"data: {_json.dumps({'type': 'error', 'message': str(exc)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ─── Feature 8: 多视频对比问答 ─────────────────────────────────────────────────

class CompareRequest(BaseModel):
    video_ids: list[str] = Field(..., min_length=2, max_length=5, description="2-5 个视频ID")
    question: str = Field(..., min_length=10, max_length=500)
    language: str = Field(default="zh")


@router.post("/compare", status_code=status.HTTP_200_OK, summary="多视频对比问答")
async def compare_videos(request: CompareRequest, db: Session = Depends(get_db)):
    """对多个视频同时检索，让 LLM 对比分析并汇总答案。"""
    from uuid import UUID as _UUID
    import time as _time

    qa_module = get_qa_module()
    start = _time.time()

    question_vec = qa_module.encode_question(request.question)
    per_video_results = []

    for vid_str in request.video_ids:
        try:
            vid_uuid = _UUID(vid_str)
        except ValueError:
            continue
        video = VideoCRUD.get_by_id(db, vid_uuid)
        if not video:
            continue
        segs = qa_module.retrieve_relevant_segments(question_vec, vid_uuid, db)
        top_segs = segs[:3]
        frames = _extract_keyframes(vid_uuid, top_segs, db)
        # 无相关片段时均匀采样兜底，保证 LLM 始终有画面可看
        if not frames:
            frames = _sample_video_frames(vid_uuid, db, n=3)
        per_video_results.append({
            "video_id": vid_str,
            "filename": video.filename,
            "duration": video.duration,
            "width": getattr(video, "width", None),
            "height": getattr(video, "height", None),
            "segments": [{"start_time": s.start_time, "end_time": s.end_time,
                          "transcript": s.transcript, "relevance_score": s.relevance_score}
                         for s in top_segs],
            "keyframes": frames,
        })

    if not per_video_results:
        raise HTTPException(status_code=404, detail={"error": "NO_VALID_VIDEOS"})

    # 构建对比 prompt（含视频元信息 + 字幕摘录 + 均匀采样帧）
    def _fmt_duration(sec):
        if not sec:
            return "未知"
        m, s = divmod(int(sec), 60)
        return f"{m}:{s:02d}"

    def _fmt_resolution(r):
        if r.get("width") and r.get("height"):
            return f"{r['width']}×{r['height']}"
        return "未知分辨率"

    if request.language == "zh":
        video_summaries = "\n\n".join(
            f"【视频{i+1}: {r['filename']}】\n"
            f"  时长：{_fmt_duration(r.get('duration'))}  分辨率：{_fmt_resolution(r)}\n"
            f"  相关片段字幕：\n" +
            (("\n".join(f"    [{s['start_time']:.0f}s] {s['transcript']}"
                        for s in r['segments'] if s.get('transcript'))) or "    （无字幕数据，请依据配图分析）")
            for i, r in enumerate(per_video_results)
        )
        compare_prompt = (
            f"用户问题：{request.question}\n\n"
            f"以下是来自 {len(per_video_results)} 个不同视频的信息摘要，每个视频同时附有代表性截帧图像：\n\n"
            f"{video_summaries}\n\n"
            "请结合上述文字信息和附图，对比各视频的内容，综合回答用户问题，"
            "并明确指出各视频之间的相似点与不同点。"
        )
    else:
        video_summaries = "\n\n".join(
            f"[Video {i+1}: {r['filename']}]\n"
            f"  Duration: {_fmt_duration(r.get('duration'))}  Resolution: {_fmt_resolution(r)}\n"
            f"  Relevant transcript segments:\n" +
            (("\n".join(f"    [{s['start_time']:.0f}s] {s['transcript']}"
                        for s in r['segments'] if s.get('transcript'))) or "    (no transcript; please analyze from attached frames)")
            for i, r in enumerate(per_video_results)
        )
        compare_prompt = (
            f"User question: {request.question}\n\n"
            f"Below are summaries and representative frames from {len(per_video_results)} videos:\n\n"
            f"{video_summaries}\n\n"
            "Using both the text summaries and the attached image frames, compare the videos "
            "and provide a comprehensive answer highlighting similarities and differences."
        )

    all_frames = [f for r in per_video_results for f in r["keyframes"][:2]]
    if not qa_module.llm_service:
        raise HTTPException(status_code=503, detail={"error": "LLM_NOT_CONFIGURED",
            "message": "LLM 服务未配置，请在 .env 中设置 GLM_API_KEY"})
    resp = qa_module.llm_service.generate_answer(compare_prompt, images=all_frames[:6])
    answer_text = resp.answer if resp and resp.answer else "无法生成对比答案。"

    return {
        "question": request.question,
        "answer": answer_text,
        "processing_time": round(_time.time() - start, 2),
        "per_video": per_video_results,
    }


# ─── Feature 2: 字幕重跑 ────────────────────────────────────────────────────────

@router.post("/retranscribe/{video_id}", status_code=status.HTTP_202_ACCEPTED,
             summary="重新运行 Whisper 语音转录")
async def retranscribe_video(video_id: UUID, db: Session = Depends(get_db)):
    """对已处理视频重新提取音频并运行 Whisper，填补 null transcript。"""
    video = VideoCRUD.get_by_id(db, video_id)
    if not video:
        raise HTTPException(status_code=404, detail={"error": "VIDEO_NOT_FOUND"})
    if video.status.value != "READY":
        raise HTTPException(status_code=400, detail={"error": "VIDEO_NOT_READY",
                                                       "message": "只有 READY 状态的视频才能重跑字幕"})
    from src.tasks.video_tasks import retranscribe_task
    task = retranscribe_task.apply_async(kwargs={"video_id": str(video_id)})
    return {"task_id": task.id, "video_id": str(video_id), "status": "queued"}


# ─── Feature 7: 视频章节自动分割 ────────────────────────────────────────────────

@router.post("/chapters/{video_id}", status_code=status.HTTP_202_ACCEPTED,
             summary="触发视频章节自动分割")
async def trigger_chapter_split(video_id: UUID, db: Session = Depends(get_db)):
    """基于 CLIP 相似度检测场景切换，自动分割章节并生成标题。"""
    video = VideoCRUD.get_by_id(db, video_id)
    if not video:
        raise HTTPException(status_code=404, detail={"error": "VIDEO_NOT_FOUND"})
    if video.status.value != "READY":
        raise HTTPException(status_code=400, detail={"error": "VIDEO_NOT_READY"})
    from src.tasks.video_tasks import chapter_split_task
    task = chapter_split_task.apply_async(kwargs={"video_id": str(video_id)})
    return {"task_id": task.id, "video_id": str(video_id), "status": "queued"}


@router.get("/chapters/{video_id}", status_code=status.HTTP_200_OK,
            summary="获取视频章节列表")
async def get_chapters(video_id: UUID, db: Session = Depends(get_db)):
    """返回已生成的章节列表（含标题、时间范围、摘要、封面帧）。"""
    from src.database.crud import VideoChapterCRUD
    video = VideoCRUD.get_by_id(db, video_id)
    if not video:
        raise HTTPException(status_code=404, detail={"error": "VIDEO_NOT_FOUND"})
    chapters = VideoChapterCRUD.get_by_video(db, video_id)
    return {
        "video_id": str(video_id),
        "chapters": [
            {
                "index": c.chapter_index,
                "start_time": c.start_time,
                "end_time": c.end_time,
                "title": c.title,
                "summary": c.summary,
                "thumbnail": c.thumbnail_b64,
            }
            for c in chapters
        ],
    }


# ─── Feature 6: 视频摘要时间轴 ─────────────────────────────────────────────────

@router.get("/timeline/{video_id}", status_code=status.HTTP_200_OK,
            summary="获取视频摘要时间轴（每分钟一句）")
async def get_timeline(video_id: UUID, db: Session = Depends(get_db)):
    """
    返回按分钟粒度的摘要时间轴。
    优先使用已分割的章节数据；若无章节则即时生成（仅用已有向量元数据，不调用 LLM）。
    """
    from src.database.crud import VideoChapterCRUD
    video = VideoCRUD.get_by_id(db, video_id)
    if not video:
        raise HTTPException(status_code=404, detail={"error": "VIDEO_NOT_FOUND"})

    chapters = VideoChapterCRUD.get_by_video(db, video_id)
    if chapters:
        return {
            "video_id": str(video_id),
            "duration": video.duration,
            "timeline": [
                {"start": c.start_time, "end": c.end_time,
                 "title": c.title or f"片段 {c.chapter_index+1}",
                 "summary": c.summary, "thumbnail": c.thumbnail_b64}
                for c in chapters
            ],
        }

    # 无章节时：按 60s 分桶，聚合向量元数据中的 transcript
    duration = video.duration or 0
    bucket_secs = 60
    buckets = []
    t = 0.0
    while t < duration:
        buckets.append({"start": t, "end": min(t + bucket_secs, duration),
                        "title": f"{int(t//60):02d}:{int(t%60):02d}", "summary": None, "thumbnail": None})
        t += bucket_secs

    return {"video_id": str(video_id), "duration": duration, "timeline": buckets}


@router.get("/tasks/{task_id}/progress", summary="查询后台任务进度")
async def get_task_progress(task_id: str):
    """
    轮询 Celery 任务进度。
    返回字段：state (pending/running/done/failed)、progress (0-100)、stage、detail。
    """
    try:
        from celery.result import AsyncResult
        from src.celery_app import celery_app
        result = AsyncResult(task_id, app=celery_app)
        state = result.state
        if state == "PENDING":
            return {"state": "pending", "progress": 0, "stage": "等待中", "detail": ""}
        if state == "PROGRESS":
            meta = result.info or {}
            return {"state": "running", "progress": meta.get("progress", 0),
                    "stage": meta.get("stage", "处理中"), "detail": meta.get("detail", "")}
        if state == "SUCCESS":
            return {"state": "done", "progress": 100, "stage": "已完成", "detail": ""}
        if state == "FAILURE":
            return {"state": "failed", "progress": 0, "stage": "失败",
                    "detail": str(result.info) if result.info else ""}
        return {"state": state.lower(), "progress": 0, "stage": state, "detail": ""}
    except Exception as e:
        return {"state": "unknown", "progress": 0, "stage": "无法查询", "detail": str(e)}


@router.get(
    "/health",
    status_code=status.HTTP_200_OK,
    summary="健康检查",
    description="检查问答服务是否正常运行",
)
async def health_check() -> dict:
    """
    健康检查端点

    Returns:
        服务状态信息
    """
    try:
        qa_module = get_qa_module()
        
        # 获取缓存指标 (Task 11.1)
        cache_metrics = qa_module.get_cache_metrics()
        
        return {
            "status": "healthy",
            "service": "qa",
            "vector_db_stats": qa_module.vector_db.get_stats(),
            "cache_metrics": cache_metrics,
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "unhealthy", "error": str(e)},
        )
