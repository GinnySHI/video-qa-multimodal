# 基于多模态大模型的视频问答系统

> 一个融合视觉、音频、文本三种模态的智能视频问答平台，支持自然语言查询视频内容。

---

## 项目简介

本系统基于多模态大模型（GLM-4V-Flash / Gemini），通过对视频进行多维度特征提取与向量化索引，实现用户以自然语言对视频内容进行精准问答。系统采用 FastAPI + Celery 异步架构，支持并发处理与生产级部署。

**技术亮点**：
- 多模态融合：视觉（CLIP）+ 音频（Whisper）+ 文本（Sentence-BERT）三路特征融合
- 异步处理：Celery 任务队列，支持大文件视频后台处理
- 语义检索：FAISS 向量数据库，毫秒级相似片段检索
- 实时推送：WebSocket 实时视频处理进度反馈
- 生产就绪：Docker Compose / Kubernetes 一键部署，Prometheus + Grafana 监控

---

## 系统架构

```
用户请求
    │
    ▼
┌─────────────────────────────────────────────┐
│              Nginx（负载均衡）               │
└─────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────┐
│           FastAPI 应用层                    │
│  /api/videos  /api/qa  /api/auth  /metrics  │
└─────────────────────────────────────────────┘
    │                           │
    ▼                           ▼
┌──────────────┐       ┌──────────────────────┐
│ Celery 任务队列│       │   问答处理流程        │
│  视频解码      │       │  1. 问题向量化        │
│  特征提取      │       │  2. FAISS 相似检索    │
└──────────────┘       │  3. 多模态 LLM 推理   │
    │                  └──────────────────────┘
    ▼
┌──────────────────────────────────────────────┐
│               数据存储层                      │
│  PostgreSQL（元数据）  FAISS（向量）  Redis（缓存）│
└──────────────────────────────────────────────┘
```

---

## 功能特性

| 功能 | 说明 |
|------|------|
| 视频上传 | 支持 MP4、AVI、MOV、MKV、TS、M2TS，最大 2GB |
| 多模态特征提取 | CLIP 视觉特征（512维）+ Whisper 音频特征 + Sentence-BERT 文本特征 |
| 语义问答 | 自然语言查询，返回答案、置信度、相关时间片段和关键帧 |
| 多轮对话 | 支持上下文连续问答 |
| 实时进度 | WebSocket 推送视频处理进度 |
| 答案缓存 | Redis 缓存热点问题（TTL 1小时），降低 LLM 调用开销 |
| 用户认证 | JWT 身份验证，RBAC 权限管理 |
| 监控告警 | Prometheus 指标采集，Grafana 可视化 |

---

## 技术栈

| 层次 | 技术 |
|------|------|
| Web 框架 | FastAPI + Uvicorn |
| 任务队列 | Celery + Redis |
| 关系数据库 | PostgreSQL + SQLAlchemy + Alembic |
| 向量数据库 | FAISS（IVF 索引，余弦相似度） |
| 缓存 | Redis |
| 视频处理 | FFmpeg + OpenCV |
| 视觉模型 | CLIP（openai/clip-vit-base-patch32） |
| 音频模型 | Whisper（openai/whisper-base） |
| 文本模型 | Sentence-BERT（all-MiniLM-L6-v2） |
| 多模态 LLM | GLM-4V-Flash（默认）/ Gemini / GPT-4V / Ollama |
| 容器化 | Docker + Docker Compose |
| 编排 | Kubernetes |
| 监控 | Prometheus + Grafana |

---

## 项目结构

```
video-qa-multimodal/
├── src/
│   ├── main.py                    # FastAPI 应用入口，注册路由和中间件
│   ├── config.py                  # YAML 配置管理，支持环境变量替换
│   ├── celery_app.py              # Celery 任务队列配置
│   ├── api/
│   │   ├── videos.py              # 视频上传、查询、删除接口
│   │   ├── qa.py                  # 问答接口
│   │   ├── auth.py                # 用户认证接口
│   │   └── schemas.py             # Pydantic 数据模型
│   ├── video_preprocessor/
│   │   └── preprocessor.py        # 视频解码、帧提取、音频/字幕提取
│   ├── feature_extractor/
│   │   └── extractor.py           # 多模态特征提取与融合
│   ├── vector_db/
│   │   └── database.py            # FAISS 向量存储与检索
│   ├── qa_module/
│   │   └── qa_processor.py        # 问题编码、片段检索、答案生成
│   ├── llm_service/
│   │   ├── service.py             # LLM 服务抽象接口
│   │   └── gemini_service.py      # Gemini 实现
│   ├── cache/
│   │   └── redis_cache.py         # Redis 缓存管理
│   ├── tasks/
│   │   └── video_tasks.py         # Celery 异步任务定义
│   ├── database/
│   │   ├── models.py              # ORM 模型（Video, Question, Answer）
│   │   ├── crud.py                # 数据库 CRUD 操作
│   │   └── connection.py          # 连接池管理
│   ├── security/
│   │   └── auth.py                # JWT 认证与 RBAC 权限
│   ├── monitoring/
│   │   ├── metrics.py             # Prometheus 指标
│   │   └── logging_config.py      # 结构化日志
│   └── middleware/
│       └── rate_limiter.py        # 速率限制（60 req/min）
├── tests/                         # 测试套件（单元测试 + 集成测试）
├── config/
│   ├── config.yaml                # 主配置文件
│   └── nginx.conf                 # Nginx 配置
├── docs/                          # 详细文档
│   ├── API_GUIDE.md
│   ├── DEPLOYMENT_GUIDE.md
│   ├── TESTING_GUIDE.md
│   └── TROUBLESHOOTING.md
├── k8s/
│   └── deployment.yaml            # Kubernetes 部署配置
├── alembic/                       # 数据库迁移脚本
├── scripts/                       # 运维脚本
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── .env.example
```

---

## 快速开始

### 前置要求

- Python 3.10+
- PostgreSQL 14+
- Redis 7+
- FFmpeg（系统安装）

### 本地开发

```bash
# 1. 克隆仓库
git clone https://github.com/GinnySHI/video-qa-multimodal.git
cd video-qa-multimodal

# 2. 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 3. 安装依赖
pip install -r requirements.txt

# 4. 配置环境变量
cp .env.example .env
# 编辑 .env，填入 API Key 和数据库信息

# 5. 初始化数据库
alembic upgrade head

# 6. 启动应用
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

# 7. 启动 Celery Worker（新终端）
celery -A src.celery_app worker --loglevel=info
```

访问 API 文档：http://localhost:8000/docs

### Docker Compose 部署（推荐）

```bash
# 配置环境变量
cp .env.example .env
# 编辑 .env 填入必要的 API Key

# 一键启动所有服务
docker-compose up -d

# 查看服务状态
docker-compose ps

# 查看日志
docker-compose logs -f app
```

| 服务 | 访问地址 |
|------|----------|
| API 文档 | http://localhost:8000/docs |
| Grafana 监控 | http://localhost:3000 |
| Prometheus | http://localhost:9090 |

---

## API 接口

### 视频管理

```http
POST   /api/videos/upload          # 上传视频
GET    /api/videos/                # 获取视频列表（支持分页和状态过滤）
GET    /api/videos/{video_id}      # 查询视频处理状态
DELETE /api/videos/{video_id}      # 删除视频
WS     /ws/videos/{video_id}/status # 实时处理进度（WebSocket）
```

### 问答

```http
POST /api/qa/ask
```

请求示例：
```json
{
  "video_id": "uuid",
  "question": "视频中的主要人物在做什么？",
  "context": []
}
```

响应示例：
```json
{
  "answer": "视频中的主要人物正在进行产品演示...",
  "confidence": 0.87,
  "relevant_segments": [
    {"start": 12.5, "end": 25.0, "score": 0.92}
  ],
  "keyframes": ["frame_0015.jpg"]
}
```

### 认证

```http
POST /api/auth/register   # 注册
POST /api/auth/login      # 登录（返回 JWT Token）
GET  /api/auth/me         # 获取当前用户
```

---

## 环境变量配置

复制 `.env.example` 为 `.env` 并填入以下配置：

```env
# LLM 服务（三选一）
LLM_SERVICE_TYPE=glm           # glm / gemini / openai / ollama
LLM_API_KEY=your_api_key_here
LLM_MODEL_NAME=glm-4v-flash

# 数据库
DB_HOST=localhost
DB_PORT=5432
DB_NAME=video_qa_db
DB_USER=postgres
DB_PASSWORD=your_password

# Redis
REDIS_HOST=localhost
REDIS_PORT=6379

# 安全
SECRET_KEY=your_secret_key
```

### 支持的 LLM 提供商

| 提供商 | 模型 | 特点 |
|--------|------|------|
| 智谱 GLM（默认） | glm-4v-flash | 国内直连，免费额度充足 |
| Google Gemini | gemini-pro-vision | 免费，60次/分钟 |
| OpenAI | gpt-4-vision | 性能最强，需付费 |
| Ollama | llava | 本地运行，无限制 |

---

## 性能指标

| 指标 | 目标值 |
|------|--------|
| 视频处理（1分钟视频，GPU） | < 30 秒 |
| 向量检索（100万向量） | < 100ms |
| 答案生成（P95） | < 5 秒 |
| 并发问答支持 | 100+ |
| API 可用性 | 99.9% |
| 缓存命中率 | > 30% |

---

## 运行测试

```bash
# 运行全部测试
pytest tests/ -v

# 运行单元测试
pytest tests/ -v -m unit

# 运行集成测试
pytest tests/ -v -m integration

# 生成覆盖率报告
pytest tests/ --cov=src --cov-report=html
```

---

## 文档

- [API 接口文档](docs/API_GUIDE.md)
- [部署指南](docs/DEPLOYMENT_GUIDE.md)
- [数据库设置](docs/DATABASE_SETUP.md)
- [测试指南](docs/TESTING_GUIDE.md)
- [故障排查](docs/TROUBLESHOOTING.md)
- [免费 API 配置](FREE_API_SETUP_GUIDE.md)

---

## License

MIT License
