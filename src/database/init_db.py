"""
数据库初始化脚本

用于创建数据库表和初始化数据
"""

import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.database.connection import engine, Base
from src.database.models import Video, Question, Answer, VideoChapter, UserAccount


def init_db():
    """
    初始化数据库 - 创建所有表

    注意：这个方法会直接创建表，不使用Alembic迁移
    """
    print("正在创建数据库表...")
    Base.metadata.create_all(bind=engine)
    _apply_migrations()
    print("数据库表创建完成！")


def _apply_migrations():
    """对已存在的数据库补充新增列（幂等，列已存在则跳过）。"""
    from sqlalchemy import text, inspect
    inspector = inspect(engine)
    tables = inspector.get_table_names()

    # ── videos 表新列 ──
    if "videos" in tables:
        existing_cols = {c["name"] for c in inspector.get_columns("videos")}
        with engine.begin() as conn:
            if "summary" not in existing_cols:
                conn.execute(text("ALTER TABLE videos ADD COLUMN summary TEXT"))
                print("  已添加列: videos.summary")
            if "suggested_questions" not in existing_cols:
                conn.execute(text("ALTER TABLE videos ADD COLUMN suggested_questions JSON"))
                print("  已添加列: videos.suggested_questions")

    # ── answers 表新列 ──
    if "answers" in tables:
        existing_cols = {c["name"] for c in inspector.get_columns("answers")}
        with engine.begin() as conn:
            if "feedback" not in existing_cols:
                conn.execute(text("ALTER TABLE answers ADD COLUMN feedback INTEGER"))
                print("  已添加列: answers.feedback")

    # ── 新表（create_all 已处理，此处仅打印确认） ──
    for tbl in ("video_chapters", "user_accounts"):
        if tbl in inspector.get_table_names():
            print(f"  表已存在: {tbl}")


def drop_db():
    """
    删除所有数据库表
    
    警告：这会删除所有数据！
    """
    print("警告：即将删除所有数据库表...")
    response = input("确认删除？(yes/no): ")
    if response.lower() == "yes":
        Base.metadata.drop_all(bind=engine)
        print("数据库表已删除！")
    else:
        print("操作已取消")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="数据库初始化工具")
    parser.add_argument(
        "action",
        choices=["init", "drop"],
        help="操作类型：init=创建表，drop=删除表"
    )
    
    args = parser.parse_args()
    
    if args.action == "init":
        init_db()
    elif args.action == "drop":
        drop_db()
