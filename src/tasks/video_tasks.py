"""
视频处理异步任务 - Task 12.1
实现视频处理和特征提取的异步任务
"""

import logging
from pathlib import Path
from uuid import UUID
from typing import Dict, Any

from celery import Task
from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy.orm import Session

from src.celery_app import celery_app
from src.database.connection import SessionLocal
from src.database.crud import VideoCRUD
from src.database.models import VideoStatus
from src.video_preprocessor.preprocessor import VideoPreprocessor, VideoDecodingError
from src.feature_extractor.extractor import FeatureExtractor
from src.vector_db.database import VectorDatabase
from src.config import settings

logger = logging.getLogger(__name__)


class VideoProcessingTask(Task):
    """
    视频处理任务基类
    实现任务状态跟踪和错误处理
    """
    
    # Only these tasks represent the main video processing pipeline;
    # chapter split and retranscribe are optional post-processing — their
    # failure should never flip the video back to FAILED.
    _PIPELINE_TASKS = {
        "src.tasks.video_tasks.process_video_task",
        "src.tasks.video_tasks.extract_features_task",
    }

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """任务失败时的回调"""
        logger.error(f"Task {task_id} failed: {exc}")

        if self.name not in self._PIPELINE_TASKS:
            return

        # 更新视频状态为FAILED
        video_id = kwargs.get("video_id") or (args[0] if args else None)
        if video_id:
            try:
                db = SessionLocal()
                VideoCRUD.update_status(
                    db=db,
                    video_id=UUID(str(video_id)),
                    status=VideoStatus.FAILED,
                    error_message=str(exc)
                )
                db.close()
            except Exception as e:
                logger.error(f"Failed to update video status: {e}")
    
    def on_success(self, retval, task_id, args, kwargs):
        """任务成功时的回调"""
        logger.info(f"Task {task_id} completed successfully")


@celery_app.task(
    base=VideoProcessingTask,
    bind=True,
    name="src.tasks.video_tasks.process_video_task",
    max_retries=3,
    default_retry_delay=60,
)
def process_video_task(self, video_id: str, video_path: str, priority: int = 5) -> Dict[str, Any]:
    """
    异步视频处理任务 (Task 12.1)
    
    执行完整的视频预处理流程：
    1. 解码视频并提取元数据
    2. 提取视频帧
    3. 提取音频（如果有）
    4. 提取字幕（如果有）
    5. 更新视频状态为READY
    
    Args:
        video_id: 视频ID
        video_path: 视频文件路径
        priority: 任务优先级 (0-9, 9最高)
        
    Returns:
        处理结果字典
        
    Raises:
        SoftTimeLimitExceeded: 任务超时
        VideoDecodingError: 视频处理失败
    """
    logger.info(f"Starting video processing task for video {video_id} with priority {priority}")

    def prog(p, stage, detail=""):
        if getattr(getattr(self, "request", None), "id", None):
            self.update_state(state="PROGRESS", meta={"progress": p, "stage": stage, "detail": detail})

    db = SessionLocal()
    try:
        prog(5, "初始化预处理器")
        preprocessor = VideoPreprocessor()

        prog(15, "解码视频元数据")
        result = preprocessor.process_video_complete(
            video_id=UUID(video_id),
            video_path=video_path,
            db=db
        )

        prog(60, "视频预处理完成", f"帧:{len(result.get('frames',[]))} 音频:{result.get('audio') is not None}")
        logger.info(f"Video {video_id} preprocessing done, triggering feature extraction")

        VideoCRUD.update_status(
            db=db,
            video_id=UUID(video_id),
            status=VideoStatus.PROCESSING,
        )

        prog(70, "已排队特征提取任务")
        extract_features_task.apply_async(
            kwargs={"video_id": video_id, "video_path": video_path},
            priority=priority
        )
        
        return {
            "video_id": video_id,
            "status": "completed",
            "frames_count": len(result.get("frames", [])),
            "has_audio": result.get("audio") is not None,
            "has_subtitles": len(result.get("subtitles", [])) > 0,
        }
        
    except SoftTimeLimitExceeded:
        logger.error(f"Video processing task for {video_id} exceeded time limit")
        VideoCRUD.update_status(
            db=db,
            video_id=UUID(video_id),
            status=VideoStatus.FAILED,
            error_message="处理超时"
        )
        raise
        
    except VideoDecodingError as e:
        logger.error(f"Video decoding failed for {video_id}: {e}")
        # 状态已在preprocessor中更新
        raise
        
    except Exception as e:
        logger.error(f"Unexpected error processing video {video_id}: {e}", exc_info=True)
        VideoCRUD.update_status(
            db=db,
            video_id=UUID(video_id),
            status=VideoStatus.FAILED,
            error_message=f"处理失败: {str(e)}"
        )
        raise
        
    finally:
        db.close()


@celery_app.task(
    base=VideoProcessingTask,
    bind=True,
    name="src.tasks.video_tasks.extract_features_task",
    max_retries=3,
    default_retry_delay=60,
)
def extract_features_task(self, video_id: str, video_path: str) -> Dict[str, Any]:
    """
    异步特征提取任务 (Task 12.1)
    
    执行多模态特征提取：
    1. 提取视觉特征
    2. 提取音频特征
    3. 提取文本特征
    4. 融合多模态特征
    5. 存储到向量数据库
    
    Args:
        video_id: 视频ID
        video_path: 视频文件路径
        
    Returns:
        特征提取结果字典
        
    Raises:
        SoftTimeLimitExceeded: 任务超时
    """
    logger.info(f"Starting feature extraction task for video {video_id}")

    def prog(p, stage, detail=""):
        if getattr(getattr(self, "request", None), "id", None):
            self.update_state(state="PROGRESS", meta={"progress": p, "stage": stage, "detail": detail})

    db = SessionLocal()
    try:
        video = VideoCRUD.get_by_id(db, UUID(video_id))
        if not video:
            raise ValueError(f"Video {video_id} not found")

        prog(5, "加载多模态模型")
        import os
        clip_model = settings.get("models.clip.model_name", "openai/clip-vit-base-patch32")
        whisper_model = settings.get("models.whisper.model_name", "openai/whisper-base")
        sbert_model = settings.get("models.sentence_bert.model_name",
                                   "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
        device = os.environ.get("MODEL_DEVICE", settings.get("models.clip.device", "cpu"))
        fusion_mode = settings.get("feature_fusion.mode", "aligned_gated")
        fusion_checkpoint = os.environ.get("FUSION_CHECKPOINT") or settings.get(
            "feature_fusion.checkpoint", None
        )
        extractor = FeatureExtractor(
            clip_model_name=clip_model,
            whisper_model_name=whisper_model,
            sbert_model_name=sbert_model,
            device=device,
            text_embedding_space=settings.get("feature_fusion.text_embedding_space", "clip"),
            fusion_mode=fusion_mode,
            fusion_checkpoint=fusion_checkpoint,
            temporal_radius_windows=settings.get(
                "feature_fusion.temporal_radius_windows", 1
            ),
        )

        prog(15, "提取视频帧")
        preprocessor = VideoPreprocessor()
        frames = preprocessor.extract_frames(video_path=video_path, duration=video.duration)

        prog(25, "提取视觉特征 (CLIP)", f"共 {len(frames)} 帧")
        visual_features = extractor.extract_visual_features(frames, UUID(video_id))
        logger.info(f"Extracted {len(visual_features)} visual features")

        prog(50, "提取音频特征 (Whisper)")
        audio_features = []
        try:
            audio_data = preprocessor.extract_audio(video_path, video.duration)
            if audio_data and audio_data.audio_segments:
                audio_features, _ = extractor.extract_audio_features(audio_data, UUID(video_id))
                logger.info(f"Extracted {len(audio_features)} audio features")
        except Exception as ae:
            logger.warning(f"Audio feature extraction skipped (non-fatal): {ae}")

        prog(65, "提取文本特征 (SBERT)")
        text_features = []
        subtitles = preprocessor.extract_subtitles(video_path)
        if subtitles:
            text_features = extractor.extract_text_features(subtitles, UUID(video_id))
            logger.info(f"Extracted {len(text_features)} text features")

        prog(75, "融合多模态特征")
        fused_features = extractor.fuse_features(
            visual_features=visual_features,
            audio_features=audio_features,
            text_features=text_features,
            video_id=UUID(video_id),
            window_size=settings.get("feature_fusion.time_window_seconds", 2.0)
        )
        logger.info(f"Created {len(fused_features)} fused features")

        prog(85, "写入向量数据库", f"{len(fused_features)} 个特征向量")
        vector_db_dim = settings.get("models.clip.embedding_dim", 512)
        vector_db_path = settings.get("vector_db.storage_path", "data/vector_db")
        vector_db = VectorDatabase(dimension=vector_db_dim, index_type="flat", index_path=vector_db_path)
        success = vector_db.store_features(UUID(video_id), fused_features)
        if success:
            vector_db.save_index()
        else:
            raise RuntimeError("Failed to store features in vector database")

        VideoCRUD.update_status(db=db, video_id=UUID(video_id), status=VideoStatus.READY)
        logger.info(f"Video {video_id} status set to READY after feature extraction")

        prog(93, "生成视频摘要与推荐问题")
        try:
            _generate_video_intelligence(video_id=video_id, video_path=video_path, frames=frames, db=db)
        except Exception as ie:
            logger.warning(f"Intelligence generation skipped: {ie}")

        prog(100, "处理完成")

        return {
            "video_id": video_id,
            "status": "completed",
            "visual_features": len(visual_features),
            "audio_features": len(audio_features),
            "text_features": len(text_features),
            "fused_features": len(fused_features),
        }
        
    except SoftTimeLimitExceeded:
        logger.error(f"Feature extraction task for {video_id} exceeded time limit")
        raise
        
    except Exception as e:
        logger.error(f"Feature extraction failed for {video_id}: {e}", exc_info=True)
        raise
        
    finally:
        db.close()


def _generate_video_intelligence(video_id: str, video_path: str, frames: list, db: Session) -> None:
    """
    在视频处理完成后，调用 LLM 生成：
    1. 视频内容摘要（2-4 句）
    2. 5 条推荐问题
    结果写入 videos 表的 summary / suggested_questions 字段。
    """
    import os, base64
    import numpy as np
    from src.llm_service.service import create_llm_service

    llm_api_key = os.environ.get("GLM_API_KEY") or os.environ.get("LLM_API_KEY") or os.environ.get("GEMINI_API_KEY")
    llm_service_type = os.environ.get("LLM_SERVICE_TYPE", "glm")
    llm_model_name = os.environ.get("LLM_MODEL_NAME", "glm-4v-flash")

    llm = create_llm_service(
        service_type=llm_service_type,
        api_key=llm_api_key,
        model_name=llm_model_name,
    )

    # 均匀抽取最多 4 帧作为视觉上下文
    sample_frames = []
    if frames:
        indices = [int(i * (len(frames) - 1) / 3) for i in range(min(4, len(frames)))]
        for idx in indices:
            frame = frames[idx]
            # Frame.image_data stores JPEG bytes; fall back to .image for numpy arrays
            img_data = getattr(frame, "image_data", None) or getattr(frame, "image", None)
            if img_data is None:
                continue
            try:
                if isinstance(img_data, bytes):
                    sample_frames.append(base64.b64encode(img_data).decode())
                else:
                    import cv2
                    if isinstance(img_data, np.ndarray):
                        _, buf = cv2.imencode(".jpg", img_data, [cv2.IMWRITE_JPEG_QUALITY, 60])
                        sample_frames.append(base64.b64encode(buf).decode())
            except Exception:
                pass

    # --- 生成摘要 ---
    summary_prompt = (
        "请根据以下视频帧图像，用2-4句话简洁描述这个视频的主要内容和核心主题。"
        "只输出摘要文字，不要加任何前缀或标签。"
    )
    summary_resp = llm.generate_answer(summary_prompt, images=sample_frames)
    summary_text = summary_resp.answer.strip() if summary_resp and summary_resp.answer else None

    # --- 生成推荐问题 ---
    questions_prompt = (
        "请根据视频内容，生成5个用户可能会提问的有价值的问题。"
        "每行输出一个问题，不要编号，不要解释，只输出问题本身。"
    )
    questions_resp = llm.generate_answer(questions_prompt, images=sample_frames)
    suggested = []
    if questions_resp and questions_resp.answer:
        for line in questions_resp.answer.strip().splitlines():
            q = line.strip().lstrip("•-–·").strip()
            if len(q) >= 5:
                suggested.append(q)
            if len(suggested) >= 5:
                break

    # 写入数据库
    VideoCRUD.update(
        db=db,
        video_id=UUID(video_id),
        summary=summary_text,
        suggested_questions=suggested if suggested else None,
    )
    logger.info(f"Intelligence generated for video {video_id}: summary={bool(summary_text)}, questions={len(suggested)}")


# ─── Feature 2: 字幕重跑 ────────────────────────────────────────────────────────

@celery_app.task(
    base=VideoProcessingTask,
    bind=True,
    name="src.tasks.video_tasks.retranscribe_task",
    max_retries=2,
    default_retry_delay=30,
)
def retranscribe_task(self, video_id: str) -> Dict[str, Any]:
    """
    对已处理视频重新运行 Whisper 语音转录，填补 null transcript。
    仅更新向量数据库中各片段的 transcript 字段，不重新生成嵌入向量。
    """
    logger.info(f"Starting retranscribe task for video {video_id}")

    def prog(p, stage, detail=""):
        if getattr(getattr(self, "request", None), "id", None):
            self.update_state(state="PROGRESS", meta={"progress": p, "stage": stage, "detail": detail})

    db = SessionLocal()
    try:
        video = VideoCRUD.get_by_id(db, UUID(video_id))
        if not video:
            raise ValueError(f"Video {video_id} not found")

        storage_dir = Path(settings.get("video.storage_dir", "./data/videos"))
        ext = Path(video.filename).suffix
        video_path = str(storage_dir / f"{video.id}{ext}")

        import os as _os
        import tempfile, subprocess as _sp
        model_name = _os.environ.get("WHISPER_MODEL",
                                     settings.get("models.whisper.model_name", "openai/whisper-base"))
        device = _os.environ.get("MODEL_DEVICE", settings.get("models.clip.device", "cpu"))

        # 先用 ffmpeg 从视频提取 16 kHz 单声道 WAV
        prog(10, "提取音频轨道")
        tmp_wav = tempfile.mktemp(suffix=".wav")
        try:
            _sp.run(
                ["ffmpeg", "-y", "-i", video_path, "-ar", "16000", "-ac", "1",
                 "-vn", "-f", "wav", tmp_wav, "-loglevel", "quiet"],
                check=True, timeout=120,
            )
        except Exception as fe:
            raise RuntimeError(f"音频提取失败: {fe}")

        prog(25, "加载 Whisper 模型", model_name)

        # 优先使用 openai-whisper；若未安装则回退到 transformers pipeline
        segments = []
        try:
            import whisper as _whisper  # openai-whisper
            wmodel = _whisper.load_model(
                model_name.replace("openai/", ""), device=device
            )
            result = wmodel.transcribe(tmp_wav, language=None, task="transcribe")
            for s in result.get("segments", []):
                segments.append({
                    "start": float(s["start"]),
                    "end":   float(s["end"]),
                    "text":  s["text"].strip(),
                })
            logger.info(f"openai-whisper: {len(segments)} segments")
        except ImportError:
            logger.info("openai-whisper not installed, using transformers ASR pipeline")
            from transformers import pipeline as _hf_pipeline
            prog(30, "加载 transformers Whisper pipeline")
            asr = _hf_pipeline(
                "automatic-speech-recognition",
                model=model_name,
                device=0 if device == "cuda" else -1,
                generate_kwargs={"task": "transcribe", "language": None},
            )
            prog(40, "语音识别转录中…", video.filename)
            out = asr(tmp_wav, return_timestamps=True,
                      chunk_length_s=30, stride_length_s=5)
            for chunk in out.get("chunks", []):
                ts = chunk.get("timestamp", (0, 0)) or (0, 0)
                segments.append({
                    "start": float(ts[0] or 0),
                    "end":   float(ts[1] or ts[0] or 0),
                    "text":  chunk.get("text", "").strip(),
                })
            logger.info(f"transformers ASR: {len(segments)} chunks")
        finally:
            try:
                _os.remove(tmp_wav)
            except Exception:
                pass

        logger.info(f"Whisper returned {len(segments)} segments total")

        prog(70, "更新向量数据库字幕", f"{len(segments)} 段转录文本")
        vector_db_path = settings.get("vector_db.storage_path", "data/vector_db")
        vector_db = VectorDatabase(dimension=512, index_type="flat", index_path=vector_db_path)

        updated = 0
        for i, seg in enumerate(segments):
            text = seg.get("text", "").strip()
            if text:
                updated += vector_db.update_transcript(
                    str(video_id), seg["start"], seg["end"], text
                )
            if i % 10 == 0:
                p = 70 + int(25 * i / max(len(segments), 1))
                prog(p, "更新向量数据库字幕", f"{i}/{len(segments)} 段")

        if updated:
            vector_db.save_index()

        prog(100, "字幕重跑完成", f"更新 {updated} 条")
        return {"video_id": video_id, "segments_found": len(segments), "metadata_updated": updated}

    except Exception as e:
        logger.error(f"Retranscribe failed for {video_id}: {e}", exc_info=True)
        raise
    finally:
        db.close()


# ─── Feature 7: 视频章节自动分割 ────────────────────────────────────────────────

@celery_app.task(
    base=VideoProcessingTask,
    bind=True,
    name="src.tasks.video_tasks.chapter_split_task",
    max_retries=2,
    default_retry_delay=30,
)
def chapter_split_task(self, video_id: str) -> Dict[str, Any]:
    """
    基于 CLIP 视觉特征的余弦相似度检测场景切换，自动分割章节。
    对每个章节调用 LLM 生成标题和摘要。
    """
    logger.info(f"Starting chapter split task for video {video_id}")

    def prog(p, stage, detail=""):
        if getattr(getattr(self, "request", None), "id", None):
            self.update_state(state="PROGRESS", meta={"progress": p, "stage": stage, "detail": detail})

    db = SessionLocal()
    try:
        video = VideoCRUD.get_by_id(db, UUID(video_id))
        if not video:
            raise ValueError(f"Video {video_id} not found")

        storage_dir = Path(settings.get("video.storage_dir", "./data/videos"))
        ext = Path(video.filename).suffix
        video_path = str(storage_dir / f"{video.id}{ext}")

        prog(5, "提取视频帧")
        preprocessor = VideoPreprocessor()

        def _frame_prog(done, total):
            pct = 5 + int(15 * done / max(total, 1))  # 5% → 20%
            prog(pct, "提取视频帧", f"{done}/{total} 帧")

        frames = preprocessor.extract_frames(video_path, video.duration, progress_callback=_frame_prog)
        if not frames:
            raise ValueError("No frames extracted")

        prog(20, "加载 CLIP 模型，计算视觉特征", f"{len(frames)} 帧")
        import os as _os
        import numpy as np
        clip_model_name = settings.get("models.clip.model_name", "openai/clip-vit-base-patch32")
        device = _os.environ.get("MODEL_DEVICE", settings.get("models.clip.device", "cpu"))
        extractor = FeatureExtractor(
            clip_model_name=clip_model_name,
            whisper_model_name=None,
            sbert_model_name=None,
            device=device,
        )
        visual_features = extractor.extract_visual_features(frames, UUID(video_id))

        if not visual_features:
            raise ValueError("No visual features extracted")

        # 计算相邻帧余弦相似度，低于阈值 → 场景切换
        threshold = 0.75
        scene_starts = [0]
        for i in range(1, len(visual_features)):
            v1 = np.array(visual_features[i-1].embedding, dtype=np.float32)
            v2 = np.array(visual_features[i].embedding, dtype=np.float32)
            norm1, norm2 = np.linalg.norm(v1), np.linalg.norm(v2)
            if norm1 > 0 and norm2 > 0:
                sim = float(np.dot(v1, v2) / (norm1 * norm2))
                if sim < threshold:
                    ts = getattr(visual_features[i], "timestamp", None)
                    if ts is not None:
                        scene_starts.append(i)
        scene_starts.append(len(visual_features))

        duration = video.duration or 0.0
        chapters_data = []
        for j in range(len(scene_starts) - 1):
            start_idx = scene_starts[j]
            end_idx = scene_starts[j + 1]
            start_ts = getattr(visual_features[start_idx], "timestamp", start_idx)
            end_ts = getattr(visual_features[min(end_idx, len(visual_features)-1)], "timestamp",
                             min(end_idx, duration))
            chapters_data.append({
                "start_idx": start_idx,
                "end_idx": end_idx,
                "start_time": float(start_ts),
                "end_time": float(end_ts),
            })

        # 限制章节数量（最多 20）
        if len(chapters_data) > 20:
            step = len(chapters_data) / 20
            chapters_data = [chapters_data[int(i * step)] for i in range(20)]
            chapters_data[-1]["end_time"] = duration

        prog(50, "场景切换检测完成", f"检测到 {len(chapters_data)} 个章节")

        # 为每个章节提取封面帧，并用 LLM 生成标题+摘要
        import base64 as _b64, subprocess as _sp
        llm_api_key = _os.environ.get("GLM_API_KEY") or _os.environ.get("LLM_API_KEY")
        llm_service_type = _os.environ.get("LLM_SERVICE_TYPE", "glm")
        llm_model_name = _os.environ.get("LLM_MODEL_NAME", "glm-4v-flash")
        from src.llm_service.service import create_llm_service
        llm = None
        if llm_api_key:
            try:
                llm = create_llm_service(service_type=llm_service_type, api_key=llm_api_key, model_name=llm_model_name)
            except Exception as _le:
                logger.warning(f"LLM service init failed, chapters will use fallback titles: {_le}")
        else:
            logger.info("No LLM API key found; chapter titles will use fallback names")

        from src.database.crud import VideoChapterCRUD
        VideoChapterCRUD.delete_by_video(db, UUID(video_id))

        chapter_rows = []
        total_ch = len(chapters_data)
        for idx, ch in enumerate(chapters_data):
            prog(50 + int(45 * idx / max(total_ch, 1)), "生成章节标题与摘要", f"{idx+1}/{total_ch} 章节")
            # 截取封面帧
            thumb_b64 = None
            try:
                cmd = ["ffmpeg", "-ss", str(ch["start_time"]), "-i", video_path,
                       "-vframes", "1", "-vf", "scale=320:-2", "-f", "image2pipe",
                       "-vcodec", "mjpeg", "-loglevel", "quiet", "-"]
                proc = _sp.run(cmd, capture_output=True, timeout=10)
                if proc.returncode == 0 and proc.stdout:
                    thumb_b64 = _b64.b64encode(proc.stdout).decode()
            except Exception:
                pass

            # LLM 生成章节标题和摘要（无 API key 时跳过，使用默认标题）
            title, summary = None, None
            if llm:
                try:
                    prompt = (
                        f"这是视频第{idx+1}章节（{ch['start_time']:.0f}s–{ch['end_time']:.0f}s）的关键帧。"
                        "请用一句话描述该章节主题作为标题，再用1-2句话描述内容摘要。"
                        "格式：\n标题：xxx\n摘要：xxx"
                    )
                    imgs = [thumb_b64] if thumb_b64 else []
                    r = llm.generate_answer(prompt, images=imgs)
                    if r and r.answer:
                        lines = r.answer.strip().splitlines()
                        for ln in lines:
                            if ln.startswith("标题：") or ln.startswith("标题:"):
                                title = ln.split("：", 1)[-1].split(":", 1)[-1].strip()
                            elif ln.startswith("摘要：") or ln.startswith("摘要:"):
                                summary = ln.split("：", 1)[-1].split(":", 1)[-1].strip()
                except Exception as le:
                    logger.warning(f"Chapter {idx} LLM title failed: {le}")

            chapter_rows.append({
                "video_id": video_id,
                "chapter_index": idx,
                "start_time": ch["start_time"],
                "end_time": ch["end_time"],
                "title": title or f"章节 {idx+1}",
                "summary": summary,
                "thumbnail_b64": thumb_b64,
            })

        prog(97, "保存章节数据")
        VideoChapterCRUD.bulk_create(db, chapter_rows)
        prog(100, "章节生成完成", f"共 {len(chapter_rows)} 个章节")
        logger.info(f"Created {len(chapter_rows)} chapters for video {video_id}")
        return {"video_id": video_id, "chapters": len(chapter_rows)}

    except Exception as e:
        logger.error(f"Chapter split failed for {video_id}: {e}", exc_info=True)
        raise
    finally:
        db.close()


@celery_app.task(name="src.tasks.video_tasks.get_task_status")
def get_task_status(task_id: str) -> Dict[str, Any]:
    """
    获取任务状态 (Task 12.1)
    
    Args:
        task_id: Celery任务ID
        
    Returns:
        任务状态信息
    """
    from celery.result import AsyncResult
    
    result = AsyncResult(task_id, app=celery_app)
    
    return {
        "task_id": task_id,
        "state": result.state,
        "info": result.info if result.info else {},
        "ready": result.ready(),
        "successful": result.successful() if result.ready() else None,
    }
