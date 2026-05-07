# 数据库模块

本模块负责数据库连接、ORM模型定义和CRUD操作。

## 目录结构

```
src/database/
├── __init__.py          # 模块导出
├── connection.py        # 数据库连接配置
├── models.py           # SQLAlchemy ORM 模型
├── crud.py             # CRUD 操作
├── init_db.py          # 数据库初始化脚本
└── README.md           # 本文件
```

## 数据库表结构

### videos 表
存储视频的基本信息和元数据

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键，视频唯一标识 |
| filename | String(255) | 文件名 |
| upload_time | DateTime | 上传时间 |
| duration | Float | 视频时长（秒） |
| status | Enum | 处理状态（UPLOADING/PROCESSING/READY/FAILED） |
| width | Integer | 分辨率宽度 |
| height | Integer | 分辨率高度 |
| format | String(50) | 视频格式 |
| video_metadata | JSONB | 元数据（fps、codec、bitrate等） |
| error_message | Text | 错误信息 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### questions 表
存储用户提出的问题

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键，问题唯一标识 |
| video_id | UUID | 外键，关联视频ID |
| text | Text | 问题文本 |
| language | String(10) | 语言代码 |
| user_id | UUID | 用户ID（可选） |
| timestamp | DateTime | 提问时间 |
| created_at | DateTime | 创建时间 |

### answers 表
存储系统生成的答案

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键，答案唯一标识 |
| question_id | UUID | 外键，关联问题ID |
| text | Text | 答案文本 |
| confidence | Float | 置信度 [0, 1] |
| relevant_segments | JSONB | 相关片段信息 |
| reasoning | Text | 推理过程 |
| created_at | DateTime | 创建时间 |

## 使用方法

### 1. 配置数据库连接

在 `.env` 文件中设置数据库凭据：

```bash
DB_USER=postgres
DB_PASSWORD=your_password
```

或在 `config/config.yaml` 中配置：

```yaml
database:
  host: localhost
  port: 5432
  name: video_qa_db
  user: ${DB_USER}
  password: ${DB_PASSWORD}
  pool_size: 10
  max_overflow: 20
```

### 2. 使用 Alembic 进行数据库迁移

初始化数据库（首次使用）：

```bash
# 运行迁移
alembic upgrade head
```

创建新的迁移：

```bash
# 自动生成迁移脚本
alembic revision --autogenerate -m "描述变更内容"

# 应用迁移
alembic upgrade head
```

回滚迁移：

```bash
# 回滚到上一个版本
alembic downgrade -1

# 回滚到指定版本
alembic downgrade <revision_id>
```

### 3. 使用 CRUD 操作

#### 创建视频记录

```python
from src.database import VideoCRUD, get_db

# 获取数据库会话
db = next(get_db())

# 创建视频
video = VideoCRUD.create(
    db=db,
    filename="example.mp4",
    duration=120.5,
    width=1920,
    height=1080,
    format="mp4",
    metadata={
        "fps": 30.0,
        "codec": "h264",
        "bitrate": 5000000,
        "hasAudio": True,
        "hasSubtitles": False
    }
)

print(f"创建视频: {video.id}")
```

#### 查询视频

```python
# 根据ID查询
video = VideoCRUD.get_by_id(db, video_id)

# 查询所有视频
videos = VideoCRUD.get_all(db, skip=0, limit=10)

# 按状态过滤
ready_videos = VideoCRUD.get_all(db, status=VideoStatus.READY)
```

#### 更新视频状态

```python
from src.database.models import VideoStatus

# 更新状态
video = VideoCRUD.update_status(
    db=db,
    video_id=video_id,
    status=VideoStatus.PROCESSING
)

# 更新失败状态
video = VideoCRUD.update_status(
    db=db,
    video_id=video_id,
    status=VideoStatus.FAILED,
    error_message="视频解码失败"
)
```

#### 删除视频

```python
# 删除视频（级联删除相关问题和答案）
success = VideoCRUD.delete(db, video_id)
```

#### 创建问题和答案

```python
from src.database import QuestionCRUD, AnswerCRUD

# 创建问题
question = QuestionCRUD.create(
    db=db,
    video_id=video_id,
    text="视频中的主角在做什么？",
    language="zh"
)

# 创建答案
answer = AnswerCRUD.create(
    db=db,
    question_id=question.id,
    text="主角正在跑步",
    confidence=0.95,
    relevant_segments=[
        {
            "start_time": 10.5,
            "end_time": 14.5,
            "relevance_score": 0.95,
            "transcript": "相关字幕文本"
        }
    ]
)
```

### 4. 在 FastAPI 中使用

```python
from fastapi import Depends
from sqlalchemy.orm import Session
from src.database import get_db, VideoCRUD

@app.get("/videos/{video_id}")
async def get_video(video_id: str, db: Session = Depends(get_db)):
    video = VideoCRUD.get_by_id(db, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="视频不存在")
    return video
```

## 数据库迁移管理

### Alembic 配置

Alembic 配置文件位于项目根目录：
- `alembic.ini` - Alembic 配置
- `alembic/env.py` - 迁移环境配置
- `alembic/versions/` - 迁移脚本目录

### 常用命令

```bash
# 查看当前版本
alembic current

# 查看迁移历史
alembic history

# 升级到最新版本
alembic upgrade head

# 降级到基础版本
alembic downgrade base

# 生成SQL脚本（不执行）
alembic upgrade head --sql
```

## 注意事项

1. **环境变量**: 确保在运行前设置了 `DB_USER` 和 `DB_PASSWORD` 环境变量
2. **数据库连接**: 确保 PostgreSQL 服务正在运行
3. **迁移管理**: 推荐使用 Alembic 进行数据库迁移，而不是直接使用 `init_db.py`
4. **级联删除**: 删除视频会自动删除相关的问题和答案
5. **事务管理**: CRUD 操作会自动提交事务，如需手动控制请使用 `db.begin()`

## 故障排查

### 连接失败

如果遇到数据库连接失败：

1. 检查 PostgreSQL 是否运行：`pg_isready`
2. 检查环境变量是否设置正确
3. 检查数据库是否存在：`psql -l`
4. 创建数据库：`createdb video_qa_db`

### 迁移失败

如果 Alembic 迁移失败：

1. 检查数据库连接
2. 查看错误日志
3. 手动回滚：`alembic downgrade -1`
4. 重新运行：`alembic upgrade head`

## 性能优化

1. **连接池**: 已配置连接池（pool_size=10, max_overflow=20）
2. **索引**: 已在常用查询字段上创建索引
3. **批量操作**: 使用批量插入提高性能
4. **查询优化**: 使用 `joinedload` 或 `selectinload` 预加载关联数据

## 相关文档

- [SQLAlchemy 文档](https://docs.sqlalchemy.org/)
- [Alembic 文档](https://alembic.sqlalchemy.org/)
- [PostgreSQL 文档](https://www.postgresql.org/docs/)
