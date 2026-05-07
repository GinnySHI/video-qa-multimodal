"""
CRUD操作模块 - 实现数据库的增删改查操作
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy.orm import Session
from sqlalchemy import desc

from .models import Video, Question, Answer, VideoStatus, VideoChapter, UserAccount


class VideoCRUD:
    """视频表的CRUD操作"""
    
    @staticmethod
    def create(
        db: Session,
        filename: str,
        duration: Optional[float] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        format: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        status: VideoStatus = VideoStatus.UPLOADING,
    ) -> Video:
        """
        创建新视频记录
        
        Args:
            db: 数据库会话
            filename: 文件名
            duration: 视频时长
            width: 分辨率宽度
            height: 分辨率高度
            format: 视频格式
            metadata: 元数据
            status: 初始状态
            
        Returns:
            创建的视频对象
        """
        video = Video(
            filename=filename,
            duration=duration,
            width=width,
            height=height,
            format=format,
            video_metadata=metadata or {},
            status=status,
        )
        db.add(video)
        db.commit()
        db.refresh(video)
        return video
    
    @staticmethod
    def get_by_id(db: Session, video_id: UUID) -> Optional[Video]:
        """
        根据ID获取视频
        
        Args:
            db: 数据库会话
            video_id: 视频ID
            
        Returns:
            视频对象或None
        """
        return db.query(Video).filter(Video.id == str(video_id)).first()
    
    @staticmethod
    def get_all(
        db: Session,
        skip: int = 0,
        limit: int = 100,
        status: Optional[VideoStatus] = None,
    ) -> List[Video]:
        """
        获取视频列表
        
        Args:
            db: 数据库会话
            skip: 跳过的记录数
            limit: 返回的最大记录数
            status: 过滤状态（可选）
            
        Returns:
            视频列表
        """
        query = db.query(Video)
        
        if status:
            query = query.filter(Video.status == status)
        
        return query.order_by(desc(Video.upload_time)).offset(skip).limit(limit).all()
    
    @staticmethod
    def update(
        db: Session,
        video_id: UUID,
        **kwargs
    ) -> Optional[Video]:
        """
        更新视频信息
        
        Args:
            db: 数据库会话
            video_id: 视频ID
            **kwargs: 要更新的字段
            
        Returns:
            更新后的视频对象或None
        """
        video = db.query(Video).filter(Video.id == str(video_id)).first()
        if not video:
            return None
        
        for key, value in kwargs.items():
            if hasattr(video, key):
                setattr(video, key, value)
        
        video.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(video)
        return video
    
    @staticmethod
    def update_status(
        db: Session,
        video_id: UUID,
        status: VideoStatus,
        error_message: Optional[str] = None,
    ) -> Optional[Video]:
        """
        更新视频状态
        
        Args:
            db: 数据库会话
            video_id: 视频ID
            status: 新状态
            error_message: 错误信息（可选）
            
        Returns:
            更新后的视频对象或None
        """
        video = db.query(Video).filter(Video.id == str(video_id)).first()
        if not video:
            return None
        
        video.status = status
        if error_message:
            video.error_message = error_message
        video.updated_at = datetime.now(timezone.utc)
        
        db.commit()
        db.refresh(video)
        return video
    
    @staticmethod
    def delete(db: Session, video_id: UUID) -> bool:
        """
        删除视频记录（级联删除相关问题和答案）
        
        Args:
            db: 数据库会话
            video_id: 视频ID
            
        Returns:
            是否删除成功
        """
        video = db.query(Video).filter(Video.id == str(video_id)).first()
        if not video:
            return False
        
        db.delete(video)
        db.commit()
        return True
    
    @staticmethod
    def count(db: Session, status: Optional[VideoStatus] = None) -> int:
        """
        统计视频数量
        
        Args:
            db: 数据库会话
            status: 过滤状态（可选）
            
        Returns:
            视频数量
        """
        query = db.query(Video)
        
        if status:
            query = query.filter(Video.status == status)
        
        return query.count()


class QuestionCRUD:
    """问题表的CRUD操作"""
    
    @staticmethod
    def create(
        db: Session,
        video_id: UUID,
        text: str,
        language: str = "zh",
        user_id: Optional[UUID] = None,
    ) -> Question:
        """
        创建新问题记录
        
        Args:
            db: 数据库会话
            video_id: 视频ID
            text: 问题文本
            language: 语言
            user_id: 用户ID（可选）
            
        Returns:
            创建的问题对象
        """
        question = Question(
            video_id=str(video_id),
            text=text,
            language=language,
            user_id=str(user_id) if user_id else None,
        )
        db.add(question)
        db.commit()
        db.refresh(question)
        return question
    
    @staticmethod
    def get_by_id(db: Session, question_id: UUID) -> Optional[Question]:
        """
        根据ID获取问题
        
        Args:
            db: 数据库会话
            question_id: 问题ID
            
        Returns:
            问题对象或None
        """
        return db.query(Question).filter(Question.id == str(question_id)).first()
    
    @staticmethod
    def get_by_video(
        db: Session,
        video_id: UUID,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Question]:
        """
        获取指定视频的问题列表
        
        Args:
            db: 数据库会话
            video_id: 视频ID
            skip: 跳过的记录数
            limit: 返回的最大记录数
            
        Returns:
            问题列表
        """
        return (
            db.query(Question)
            .filter(Question.video_id == str(video_id))
            .order_by(desc(Question.timestamp))
            .offset(skip)
            .limit(limit)
            .all()
        )
    
    @staticmethod
    def delete(db: Session, question_id: UUID) -> bool:
        """
        删除问题记录（级联删除相关答案）
        
        Args:
            db: 数据库会话
            question_id: 问题ID
            
        Returns:
            是否删除成功
        """
        question = db.query(Question).filter(Question.id == str(question_id)).first()
        if not question:
            return False
        
        db.delete(question)
        db.commit()
        return True


class AnswerCRUD:
    """答案表的CRUD操作"""
    
    @staticmethod
    def create(
        db: Session,
        question_id: UUID,
        text: str,
        confidence: float,
        relevant_segments: Optional[List[Dict[str, Any]]] = None,
        reasoning: Optional[str] = None,
    ) -> Answer:
        """
        创建新答案记录
        
        Args:
            db: 数据库会话
            question_id: 问题ID
            text: 答案文本
            confidence: 置信度
            relevant_segments: 相关片段信息
            reasoning: 推理过程
            
        Returns:
            创建的答案对象
        """
        answer = Answer(
            question_id=str(question_id),
            text=text,
            confidence=confidence,
            relevant_segments=relevant_segments or [],
            reasoning=reasoning,
        )
        db.add(answer)
        db.commit()
        db.refresh(answer)
        return answer
    
    @staticmethod
    def get_by_id(db: Session, answer_id: UUID) -> Optional[Answer]:
        """
        根据ID获取答案
        
        Args:
            db: 数据库会话
            answer_id: 答案ID
            
        Returns:
            答案对象或None
        """
        return db.query(Answer).filter(Answer.id == str(answer_id)).first()
    
    @staticmethod
    def get_by_question(db: Session, question_id: UUID) -> List[Answer]:
        """
        获取指定问题的答案列表
        
        Args:
            db: 数据库会话
            question_id: 问题ID
            
        Returns:
            答案列表
        """
        return (
            db.query(Answer)
            .filter(Answer.question_id == str(question_id))
            .order_by(desc(Answer.created_at))
            .all()
        )
    
    @staticmethod
    def set_feedback(db: Session, answer_id: UUID, feedback: int) -> Optional[Answer]:
        """设置答案反馈（1=点赞，-1=点踩，0=撤销）"""
        answer = db.query(Answer).filter(Answer.id == str(answer_id)).first()
        if not answer:
            return None
        answer.feedback = feedback if feedback in (1, -1) else None
        db.commit()
        db.refresh(answer)
        return answer

    @staticmethod
    def delete(db: Session, answer_id: UUID) -> bool:
        """
        删除答案记录

        Args:
            db: 数据库会话
            answer_id: 答案ID

        Returns:
            是否删除成功
        """
        answer = db.query(Answer).filter(Answer.id == str(answer_id)).first()
        if not answer:
            return False

        db.delete(answer)
        db.commit()
        return True


class VideoChapterCRUD:
    """视频章节表的CRUD操作"""

    @staticmethod
    def get_by_video(db: Session, video_id: UUID) -> List[VideoChapter]:
        return (
            db.query(VideoChapter)
            .filter(VideoChapter.video_id == str(video_id))
            .order_by(VideoChapter.chapter_index)
            .all()
        )

    @staticmethod
    def delete_by_video(db: Session, video_id: UUID) -> int:
        n = db.query(VideoChapter).filter(VideoChapter.video_id == str(video_id)).delete()
        db.commit()
        return n

    @staticmethod
    def bulk_create(db: Session, chapters: List[Dict[str, Any]]) -> List[VideoChapter]:
        objs = [VideoChapter(**c) for c in chapters]
        db.add_all(objs)
        db.commit()
        for o in objs:
            db.refresh(o)
        return objs


class UserAccountCRUD:
    """用户账户CRUD操作"""

    @staticmethod
    def create(db: Session, username: str, hashed_password: str,
               email: Optional[str] = None, role: str = "user") -> UserAccount:
        user = UserAccount(username=username, hashed_password=hashed_password,
                           email=email, role=role)
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def get_by_username(db: Session, username: str) -> Optional[UserAccount]:
        return db.query(UserAccount).filter(UserAccount.username == username).first()

    @staticmethod
    def get_by_id(db: Session, user_id: str) -> Optional[UserAccount]:
        return db.query(UserAccount).filter(UserAccount.id == user_id).first()

    @staticmethod
    def update_last_login(db: Session, user_id: str) -> None:
        from datetime import datetime, timezone
        db.query(UserAccount).filter(UserAccount.id == user_id).update(
            {"last_login": datetime.now(timezone.utc)}
        )
        db.commit()
