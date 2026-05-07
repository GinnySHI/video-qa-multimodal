# 数据库设置指南

本文档介绍如何设置和使用多模态视频问答系统的PostgreSQL数据库。

## 前置要求

- PostgreSQL 14+ 已安装并运行
- Python 3.10+
- 已安装项目依赖（`pip install -r requirements.txt`）

## 快速开始

### 1. 安装 PostgreSQL

#### Windows
下载并安装 [PostgreSQL for Windows](https://www.postgresql.org/download/windows/)

#### macOS
```bash
brew install postgresql@14
brew services start postgresql@14
```

#### Linux (Ubuntu/Debian)
```bash
sudo apt update
sudo apt install postgresql postgresql-contrib
sudo systemctl start postgresql
```

### 2. 创建数据库

```bash
# 切换到 postgres 用户
sudo -u postgres psql

# 在 PostgreSQL 命令行中执行
CREATE DATABASE video_qa_db;
CREATE USER your_username WITH PASSWORD 'your_password';
GRANT ALL PRIVILEGES ON DATABASE video_qa_db TO your_username;
\q
```

### 3. 配置环境变量

复制 `.env.example` 为 `.env` 并填入数据库凭据：

```bash
cp .env.example .env
```

编辑 `.env` 文件：

```env
DB_USER=your_username
DB_PASSWORD=your_password
```

### 4. 运行数据库迁移

使用 Alembic 创建数据库表：

```bash
# 升级到最新版本
alembic upgrade head
```

### 5. 验证安装

运行测试以验证数据库设置：

```bash
python -m pytest tests/test_database.py -v
```

## 数据库迁移管理

### 查看当前版本

```bash
alembic current
```

### 查看迁移历史

```bash
alembic history --verbose
```

### 创建新迁移

当修改了数据库模型后，创建新的迁移脚本：

```bash
# 自动生成迁移（需要数据库连接）
alembic revision --autogenerate -m "描述你的变更"

# 手动创建迁移
alembic revision -m "描述你的变更"
```

### 应用迁移

```bash
# 升级到最新版本
alembic upgrade head

# 升级到特定版本
alembic upgrade <revision_id>

# 升级一个版本
alembic upgrade +1
```

### 回滚迁移

```bash
# 回滚到上一个版本
alembic downgrade -1

# 回滚到特定版本
alembic downgrade <revision_id>

# 回滚所有迁移
alembic downgrade base
```

### 生成 SQL 脚本（不执行）

```bash
# 生成升级 SQL
alembic upgrade head --sql > upgrade.sql

# 生成降级 SQL
alembic downgrade -1 --sql > downgrade.sql
```

## 使用数据库 API

### 基本 CRUD 操作

#### 创建视频记录

```python
from src.database import VideoCRUD, get_db, VideoStatus

# 获取数据库会话
db = next(get_db())

try:
    # 创建视频
    video = VideoCRUD.create(
        db=db,
        filename="example.mp4",
        duration=120.5,
        width=1920,
        height=1080,
        format="mp4",
        video_metadata={
            "fps": 30.0,
            "codec": "h264",
            "bitrate": 5000000,
            "hasAudio": True,
            "hasSubtitles": False,
            "language": "zh"
        },
        status=VideoStatus.UPLOADING
    )
    
    print(f"视频创建成功: {video.id}")
    
finally:
    db.close()
```

#### 查询视频

```python
from uuid import UUID

# 根据 ID 查询
video_id = UUID("550e8400-e29b-41d4-a716-446655440000")
video = VideoCRUD.get_by_id(db, video_id)

if video:
    print(f"视频: {video.filename}, 状态: {video.status}")
else:
    print("视频不存在")

# 查询所有视频
videos = VideoCRUD.get_all(db, skip=0, limit=10)
for video in videos:
    print(f"{video.id}: {video.filename}")

# 按状态过滤
ready_videos = VideoCRUD.get_all(db, status=VideoStatus.READY)
```

#### 更新视频

```python
# 更新视频信息
video = VideoCRUD.update(
    db=db,
    video_id=video_id,
    duration=125.0,
    width=1920,
    height=1080
)

# 更新视频状态
video = VideoCRUD.update_status(
    db=db,
    video_id=video_id,
    status=VideoStatus.PROCESSING
)

# 更新为失败状态
video = VideoCRUD.update_status(
    db=db,
    video_id=video_id,
    status=VideoStatus.FAILED,
    error_message="视频解码失败：不支持的编码格式"
)
```

#### 删除视频

```python
# 删除视频（会级联删除相关的问题和答案）
success = VideoCRUD.delete(db, video_id)
if success:
    print("视频删除成功")
else:
    print("视频不存在")
```

#### 创建问题和答案

```python
from src.database import QuestionCRUD, AnswerCRUD

# 创建问题
question = QuestionCRUD.create(
    db=db,
    video_id=video_id,
    text="视频中的主角在做什么？",
    language="zh",
    user_id=None  # 可选
)

# 创建答案
answer = AnswerCRUD.create(
    db=db,
    question_id=question.id,
    text="主角正在公园里跑步锻炼",
    confidence=0.95,
    relevant_segments=[
        {
            "start_time": 10.5,
            "end_time": 14.5,
            "relevance_score": 0.95,
            "transcript": "我每天早上都会来这里跑步"
        },
        {
            "start_time": 20.0,
            "end_time": 25.0,
            "relevance_score": 0.88,
            "transcript": "跑步是我最喜欢的运动"
        }
    ],
    reasoning="根据视频中的画面和字幕，主角在公园的跑道上进行晨跑"
)

print(f"答案创建成功，置信度: {answer.confidence}")
```

#### 查询问题和答案

```python
# 查询视频的所有问题
questions = QuestionCRUD.get_by_video(db, video_id, skip=0, limit=10)
for question in questions:
    print(f"问题: {question.text}")
    
    # 查询问题的答案
    answers = AnswerCRUD.get_by_question(db, question.id)
    for answer in answers:
        print(f"  答案: {answer.text} (置信度: {answer.confidence})")
```

### 在 FastAPI 中使用

```python
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List

from src.database import get_db, VideoCRUD, VideoStatus
from src.database.models import Video

app = FastAPI()

@app.get("/videos/{video_id}")
async def get_video(video_id: UUID, db: Session = Depends(get_db)):
    """获取视频信息"""
    video = VideoCRUD.get_by_id(db, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="视频不存在")
    return video

@app.get("/videos/")
async def list_videos(
    skip: int = 0,
    limit: int = 10,
    status: VideoStatus = None,
    db: Session = Depends(get_db)
):
    """获取视频列表"""
    videos = VideoCRUD.get_all(db, skip=skip, limit=limit, status=status)
    return videos

@app.post("/videos/")
async def create_video(
    filename: str,
    duration: float = None,
    db: Session = Depends(get_db)
):
    """创建视频记录"""
    video = VideoCRUD.create(
        db=db,
        filename=filename,
        duration=duration,
        status=VideoStatus.UPLOADING
    )
    return video

@app.delete("/videos/{video_id}")
async def delete_video(video_id: UUID, db: Session = Depends(get_db)):
    """删除视频"""
    success = VideoCRUD.delete(db, video_id)
    if not success:
        raise HTTPException(status_code=404, detail="视频不存在")
    return {"message": "视频删除成功"}
```

## 数据库维护

### 备份数据库

```bash
# 备份整个数据库
pg_dump -U your_username video_qa_db > backup.sql

# 备份特定表
pg_dump -U your_username -t videos video_qa_db > videos_backup.sql

# 压缩备份
pg_dump -U your_username video_qa_db | gzip > backup.sql.gz
```

### 恢复数据库

```bash
# 从备份恢复
psql -U your_username video_qa_db < backup.sql

# 从压缩备份恢复
gunzip -c backup.sql.gz | psql -U your_username video_qa_db
```

### 清理数据

```python
from src.database import VideoCRUD, get_db, VideoStatus

db = next(get_db())

# 删除所有失败的视频
failed_videos = VideoCRUD.get_all(db, status=VideoStatus.FAILED)
for video in failed_videos:
    VideoCRUD.delete(db, video.id)
    print(f"已删除失败视频: {video.id}")
```

### 数据库性能优化

#### 创建索引

```sql
-- 为常用查询字段创建索引（已在迁移中包含）
CREATE INDEX idx_videos_status ON videos(status);
CREATE INDEX idx_videos_upload_time ON videos(upload_time);
CREATE INDEX idx_questions_video_id ON questions(video_id);
CREATE INDEX idx_answers_question_id ON answers(question_id);
```

#### 分析查询性能

```sql
-- 查看查询计划
EXPLAIN ANALYZE SELECT * FROM videos WHERE status = 'READY';

-- 查看表统计信息
SELECT * FROM pg_stat_user_tables WHERE relname = 'videos';
```

#### 定期维护

```sql
-- 更新统计信息
ANALYZE videos;
ANALYZE questions;
ANALYZE answers;

-- 清理死元组
VACUUM videos;
VACUUM questions;
VACUUM answers;

-- 完全清理和分析
VACUUM FULL ANALYZE;
```

## 故障排查

### 连接失败

**问题**: `psycopg2.OperationalError: connection to server failed`

**解决方案**:
1. 检查 PostgreSQL 是否运行: `pg_isready`
2. 检查环境变量是否正确设置
3. 检查 `config/config.yaml` 中的数据库配置
4. 检查防火墙设置

### 认证失败

**问题**: `fe_sendauth: no password supplied`

**解决方案**:
1. 确保 `.env` 文件中设置了 `DB_PASSWORD`
2. 检查 PostgreSQL 的 `pg_hba.conf` 配置
3. 重启 PostgreSQL 服务

### 数据库不存在

**问题**: `database "video_qa_db" does not exist`

**解决方案**:
```bash
# 创建数据库
createdb -U your_username video_qa_db

# 或在 psql 中
psql -U postgres
CREATE DATABASE video_qa_db;
```

### 迁移失败

**问题**: Alembic 迁移失败

**解决方案**:
```bash
# 查看当前版本
alembic current

# 查看迁移历史
alembic history

# 回滚到上一个版本
alembic downgrade -1

# 重新运行迁移
alembic upgrade head

# 如果需要，删除 alembic_version 表并重新开始
psql -U your_username video_qa_db
DROP TABLE alembic_version;
\q
alembic upgrade head
```

### 权限问题

**问题**: `permission denied for table videos`

**解决方案**:
```sql
-- 授予用户权限
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO your_username;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO your_username;
```

## 最佳实践

1. **使用连接池**: 已配置连接池（pool_size=10, max_overflow=20）
2. **事务管理**: CRUD 操作自动管理事务，复杂操作使用 `db.begin()`
3. **错误处理**: 始终使用 try-finally 确保数据库会话关闭
4. **索引优化**: 为常用查询字段创建索引
5. **定期备份**: 设置自动备份任务
6. **监控性能**: 使用 `pg_stat_statements` 监控慢查询
7. **使用迁移**: 始终使用 Alembic 管理数据库变更
8. **环境隔离**: 开发、测试、生产使用不同的数据库

## 相关资源

- [PostgreSQL 官方文档](https://www.postgresql.org/docs/)
- [SQLAlchemy 文档](https://docs.sqlalchemy.org/)
- [Alembic 文档](https://alembic.sqlalchemy.org/)
- [psycopg2 文档](https://www.psycopg.org/docs/)
