"""Initial migration: create videos, questions, and answers tables

Revision ID: 001
Revises: 
Create Date: 2024-01-15 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    创建数据库表结构
    """
    # 创建视频状态枚举类型
    videostatus_enum = postgresql.ENUM(
        'UPLOADING', 'PROCESSING', 'READY', 'FAILED',
        name='videostatus',
        create_type=True
    )
    videostatus_enum.create(op.get_bind(), checkfirst=True)
    
    # 创建 videos 表
    op.create_table(
        'videos',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('filename', sa.String(255), nullable=False),
        sa.Column('upload_time', sa.DateTime(), nullable=False),
        sa.Column('duration', sa.Float(), nullable=True),
        sa.Column('status', videostatus_enum, nullable=False),
        sa.Column('width', sa.Integer(), nullable=True),
        sa.Column('height', sa.Integer(), nullable=True),
        sa.Column('format', sa.String(50), nullable=True),
        sa.Column('video_metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    
    # 创建索引
    op.create_index('ix_videos_id', 'videos', ['id'])
    op.create_index('ix_videos_status', 'videos', ['status'])
    
    # 创建 questions 表
    op.create_table(
        'questions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('video_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('language', sa.String(10), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('timestamp', sa.DateTime(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['video_id'], ['videos.id'], ondelete='CASCADE'),
    )
    
    # 创建索引
    op.create_index('ix_questions_id', 'questions', ['id'])
    op.create_index('ix_questions_video_id', 'questions', ['video_id'])
    op.create_index('ix_questions_user_id', 'questions', ['user_id'])
    
    # 创建 answers 表
    op.create_table(
        'answers',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('question_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=False),
        sa.Column('relevant_segments', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('reasoning', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['question_id'], ['questions.id'], ondelete='CASCADE'),
    )
    
    # 创建索引
    op.create_index('ix_answers_id', 'answers', ['id'])
    op.create_index('ix_answers_question_id', 'answers', ['question_id'])


def downgrade() -> None:
    """
    删除数据库表结构
    """
    # 删除表（按依赖关系逆序）
    op.drop_index('ix_answers_question_id', table_name='answers')
    op.drop_index('ix_answers_id', table_name='answers')
    op.drop_table('answers')
    
    op.drop_index('ix_questions_user_id', table_name='questions')
    op.drop_index('ix_questions_video_id', table_name='questions')
    op.drop_index('ix_questions_id', table_name='questions')
    op.drop_table('questions')
    
    op.drop_index('ix_videos_status', table_name='videos')
    op.drop_index('ix_videos_id', table_name='videos')
    op.drop_table('videos')
    
    # 删除枚举类型
    videostatus_enum = postgresql.ENUM(
        'UPLOADING', 'PROCESSING', 'READY', 'FAILED',
        name='videostatus'
    )
    videostatus_enum.drop(op.get_bind(), checkfirst=True)
