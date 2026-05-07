"""
数据库连接管理模块
"""

import os
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session, DeclarativeBase

from src.config import settings


class Base(DeclarativeBase):
    """SQLAlchemy 声明式基类"""
    pass


def get_database_url() -> str:
    """
    构建数据库连接URL
    
    Returns:
        数据库连接字符串
    """
    db_config = settings.get("database", {})
    
    # 从环境变量或配置文件获取数据库凭据（环境变量优先）
    user = os.getenv("DB_USER", db_config.get("user", "postgres"))
    password = os.getenv("DB_PASSWORD", db_config.get("password", ""))
    host = os.getenv("DB_HOST", db_config.get("host", "localhost"))
    port = os.getenv("DB_PORT", str(db_config.get("port", 5432)))
    database = os.getenv("DB_NAME", db_config.get("name", "video_qa_db"))
    
    return f"postgresql://{user}:{password}@{host}:{port}/{database}"


# 创建数据库引擎
database_url = get_database_url()
engine = create_engine(
    database_url,
    pool_size=settings.get("database.pool_size", 10),
    max_overflow=settings.get("database.max_overflow", 20),
    pool_pre_ping=True,  # 连接前检查连接是否有效
    echo=settings.get("app.debug", False),  # 开发模式下打印SQL语句
)

# 创建会话工厂
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """
    获取数据库会话的依赖注入函数
    
    Yields:
        数据库会话对象
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
