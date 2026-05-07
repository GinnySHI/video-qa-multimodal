"""
Pytest配置和共享fixtures
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from src.database.models import Base


@pytest.fixture
def sample_video_path():
    """示例视频路径fixture"""
    return "tests/data/sample_video.mp4"


@pytest.fixture
def sample_question():
    """示例问题fixture"""
    return "视频中的主角在做什么？"


@pytest.fixture
def db_session():
    """数据库会话fixture - 使用SQLite内存数据库进行测试"""
    # 创建内存数据库
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    
    # 创建会话
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    
    try:
        yield session
    finally:
        session.close()
