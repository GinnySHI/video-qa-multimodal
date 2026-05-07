"""
数据库模块 - 负责数据库连接、ORM模型和CRUD操作
"""

from .connection import get_db, engine, SessionLocal
from .models import Video, Question, Answer
from .crud import VideoCRUD, QuestionCRUD, AnswerCRUD

__all__ = [
    "get_db",
    "engine",
    "SessionLocal",
    "Video",
    "Question",
    "Answer",
    "VideoCRUD",
    "QuestionCRUD",
    "AnswerCRUD",
]
