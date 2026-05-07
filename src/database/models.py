"""
SQLAlchemy ORM 数据模型
"""

from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    Boolean,
    DateTime,
    Text,
    ForeignKey,
    Enum as SQLEnum,
    JSON,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import relationship
import enum

from .connection import Base


def utc_now():
    """返回当前UTC时间"""
    return datetime.now(timezone.utc)


# 使用类型适配器：PostgreSQL使用JSONB，其他数据库使用JSON
JSONType = JSON().with_variant(JSONB(), 'postgresql')


class ChapterStatus(str, enum.Enum):
    """章节处理状态"""
    PENDING = "PENDING"
    READY = "READY"


class VideoStatus(str, enum.Enum):
    """视频处理状态枚举"""
    UPLOADING = "UPLOADING"
    PROCESSING = "PROCESSING"
    READY = "READY"
    FAILED = "FAILED"


class Video(Base):
    """
    视频表模型
    
    存储视频的基本信息和元数据
    """
    __tablename__ = "videos"
    
    # 主键 - 使用通用UUID类型
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()), index=True)
    
    # 基本信息
    filename = Column(String(255), nullable=False)
    upload_time = Column(DateTime, default=utc_now, nullable=False)
    duration = Column(Float, nullable=True)  # 视频时长（秒）
    status = Column(SQLEnum(VideoStatus), default=VideoStatus.UPLOADING, nullable=False, index=True)
    
    # 视频属性
    width = Column(Integer, nullable=True)  # 分辨率宽度
    height = Column(Integer, nullable=True)  # 分辨率高度
    format = Column(String(50), nullable=True)  # 视频格式
    
    # 元数据（使用JSON/JSONB存储复杂结构）
    video_metadata = Column(JSONType, nullable=True)
    # video_metadata 结构示例:
    # {
    #   "fps": 30.0,
    #   "codec": "h264",
    #   "bitrate": 5000000,
    #   "hasAudio": true,
    #   "hasSubtitles": false,
    #   "language": "zh"
    # }
    
    # 错误信息（处理失败时记录）
    error_message = Column(Text, nullable=True)

    # LLM 生成内容（处理完成后异步生成）
    summary = Column(Text, nullable=True)                     # 视频内容摘要
    suggested_questions = Column(JSONType, nullable=True)     # 推荐问题列表 List[str]
    
    # 时间戳
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)
    
    # 关系
    questions = relationship("Question", back_populates="video", cascade="all, delete-orphan")
    chapters = relationship("VideoChapter", back_populates="video", cascade="all, delete-orphan", order_by="VideoChapter.chapter_index")
    
    def __repr__(self):
        return f"<Video(id={self.id}, filename={self.filename}, status={self.status})>"


class Question(Base):
    """
    问题表模型
    
    存储用户提出的问题
    """
    __tablename__ = "questions"
    
    # 主键
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()), index=True)
    
    # 外键
    video_id = Column(String(36), ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # 问题内容
    text = Column(Text, nullable=False)
    language = Column(String(10), default="zh", nullable=False)
    
    # 用户信息（可选）
    user_id = Column(String(36), nullable=True, index=True)
    
    # 时间戳
    timestamp = Column(DateTime, default=utc_now, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    
    # 关系
    video = relationship("Video", back_populates="questions")
    answers = relationship("Answer", back_populates="question", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Question(id={self.id}, video_id={self.video_id}, text={self.text[:50]})>"


class Answer(Base):
    """
    答案表模型
    
    存储系统生成的答案
    """
    __tablename__ = "answers"
    
    # 主键
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()), index=True)
    
    # 外键
    question_id = Column(String(36), ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # 答案内容
    text = Column(Text, nullable=False)
    confidence = Column(Float, nullable=False)  # 置信度 [0, 1]
    
    # 相关片段信息（使用JSON/JSONB存储）
    relevant_segments = Column(JSONType, nullable=True)
    # relevant_segments 结构示例:
    # [
    #   {
    #     "start_time": 10.5,
    #     "end_time": 14.5,
    #     "relevance_score": 0.95,
    #     "transcript": "相关字幕文本"
    #   }
    # ]
    
    # 推理过程（可选）
    reasoning = Column(Text, nullable=True)

    # 用户反馈：1=点赞，-1=点踩，NULL=无反馈
    feedback = Column(Integer, nullable=True)

    # 时间戳
    created_at = Column(DateTime, default=utc_now, nullable=False)

    # 关系
    question = relationship("Question", back_populates="answers")
    
    def __repr__(self):
        return f"<Answer(id={self.id}, question_id={self.question_id}, confidence={self.confidence})>"


class VideoChapter(Base):
    """
    视频章节表 - 存储自动分割的章节信息（Feature 7）
    """
    __tablename__ = "video_chapters"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()), index=True)
    video_id = Column(String(36), ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True)

    chapter_index = Column(Integer, nullable=False)   # 0-based
    start_time = Column(Float, nullable=False)        # 秒
    end_time = Column(Float, nullable=False)          # 秒
    title = Column(String(200), nullable=True)        # LLM 生成标题
    summary = Column(Text, nullable=True)             # LLM 生成摘要（摘要时间轴用）
    thumbnail_b64 = Column(Text, nullable=True)       # 封面帧 base64 JPEG

    created_at = Column(DateTime, default=utc_now, nullable=False)

    video = relationship("Video", back_populates="chapters")

    def __repr__(self):
        return f"<VideoChapter(video={self.video_id}, idx={self.chapter_index}, {self.start_time:.1f}s-{self.end_time:.1f}s)>"


class UserAccount(Base):
    """
    用户账户表（Feature 9: 用户登录系统）
    """
    __tablename__ = "user_accounts"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()), index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(200), unique=True, nullable=True, index=True)
    hashed_password = Column(String(200), nullable=False)
    role = Column(String(20), default="user", nullable=False)  # user / admin
    is_active = Column(Boolean, default=True, nullable=False)

    created_at = Column(DateTime, default=utc_now, nullable=False)
    last_login = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<UserAccount(username={self.username}, role={self.role})>"
