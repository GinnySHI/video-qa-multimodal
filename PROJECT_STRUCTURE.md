# 项目结构说明

本文档详细说明了多模态视频问答系统的项目结构和各个文件的作用。

## 目录结构

```
multimodal-video-qa-system/
│
├── .kiro/                          # Kiro规范文件
│   └── specs/
│       └── multimodal-video-qa-system/
│           ├── .config.kiro        # 规范配置
│           ├── requirements.md     # 需求文档
│           ├── design.md           # 设计文档
│           └── tasks.md            # 任务列表
│
├── src/                            # 源代码目录
│   ├── __init__.py                 # 包初始化
│   ├── main.py                     # FastAPI应用入口
│   ├── config.py                   # 配置管理模块
│   │
│   ├── video_preprocessor/         # 视频预处理模块
│   │   ├── __init__.py
│   │   └── preprocessor.py         # 视频解码、帧提取、音频/字幕提取
│   │
│   ├── feature_extractor/          # 特征提取模块
│   │   ├── __init__.py
│   │   └── extractor.py            # CLIP、Whisper、Sentence-BERT特征提取
│   │
│   ├── vector_db/                  # 向量数据库模块
│   │   ├── __init__.py
│   │   └── database.py             # FAISS向量存储和检索
│   │
│   ├── qa_module/                  # 问答处理模块
│   │   ├── __init__.py
│   │   └── qa_processor.py         # 问题编码、片段检索、答案生成
│   │
│   ├── models/                     # 数据模型定义
│   │   ├── __init__.py
│   │   ├── video.py                # 视频模型（Video, VideoStatus, Resolution等）
│   │   ├── feature.py              # 特征模型（FeatureVector, Modality）
│   │   └── question.py             # 问答模型（Question, Answer, VideoSegment）
│   │
│   └── utils/                      # 工具函数
│       ├── __init__.py
│       ├── validators.py           # 输入验证（格式、大小检查）
│       └── helpers.py              # 辅助函数（向量归一化、相似度计算）
│
├── tests/                          # 测试代码
│   ├── __init__.py
│   ├── conftest.py                 # Pytest配置和fixtures
│   └── test_config.py              # 配置模块测试
│
├── config/                         # 配置文件目录
│   └── config.yaml                 # 主配置文件（模型、数据库、性能等）
│
├── data/                           # 数据目录（不提交到git）
│   ├── videos/                     # 视频文件存储
│   ├── temp/                       # 临时文件
│   ├── vector_db/                  # 向量数据库存储
│   └── .gitkeep                    # 保持目录结构
│
├── logs/                           # 日志目录（不提交到git）
│
├── .env.example                    # 环境变量模板
├── .gitignore                      # Git忽略文件配置
├── .pre-commit-config.yaml         # Pre-commit钩子配置
├── docker-compose.yml              # Docker Compose配置
├── Dockerfile                      # Docker镜像构建文件
├── Makefile                        # 便捷命令集合
├── pyproject.toml                  # Python项目配置（black、isort、mypy等）
├── pytest.ini                      # Pytest配置
├── requirements.txt                # Python依赖列表
├── setup.py                        # 项目安装脚本
├── README.md                       # 项目说明文档
├── SETUP_GUIDE.md                  # 详细设置指南
└── PROJECT_STRUCTURE.md            # 本文档
```

## 核心模块说明

### 1. 视频预处理模块 (src/video_preprocessor/)

**职责**:
- 视频文件解码和格式转换
- 按指定帧率提取关键帧
- 提取音频轨道并分段
- 解析字幕文件（SRT、VTT格式）
- 生成视频元数据

**主要类**:
- `VideoPreprocessor`: 视频预处理器主类

**依赖**:
- FFmpeg: 视频解码
- OpenCV: 图像处理

### 2. 特征提取模块 (src/feature_extractor/)

**职责**:
- 使用CLIP模型提取视觉特征（512维）
- 使用Whisper模型提取音频特征（512维）
- 使用Sentence-BERT提取文本特征（768维）
- 实现跨模态特征融合
- 特征归一化和降维

**主要类**:
- `FeatureExtractor`: 多模态特征提取器

**依赖**:
- transformers: 预训练模型
- torch: 深度学习框架

### 3. 向量数据库模块 (src/vector_db/)

**职责**:
- 高效存储高维向量
- 基于余弦相似度的快速检索
- 支持批量插入和删除
- 索引管理和优化

**主要类**:
- `VectorDatabase`: 向量数据库接口

**依赖**:
- FAISS: 向量检索库

### 4. 问答处理模块 (src/qa_module/)

**职责**:
- 问题理解和编码
- 检索相关视频片段
- 调用多模态大模型生成答案
- 答案后处理和置信度评估

**主要类**:
- `QuestionAnsweringModule`: 问答处理器

**依赖**:
- OpenAI API 或本地多模态模型

### 5. 数据模型 (src/models/)

**定义的模型**:
- `Video`: 视频信息（ID、文件名、时长、状态等）
- `VideoStatus`: 视频处理状态枚举
- `FeatureVector`: 特征向量（ID、视频ID、时间戳、嵌入向量等）
- `Modality`: 模态类型枚举
- `Question`: 问题信息
- `Answer`: 答案信息
- `VideoSegment`: 视频片段信息

**特点**:
- 使用Pydantic进行数据验证
- 包含完整的类型注解
- 提供示例数据

### 6. 工具函数 (src/utils/)

**提供的工具**:
- `validate_video_format()`: 验证视频格式
- `validate_file_size()`: 验证文件大小
- `normalize_vector()`: L2向量归一化
- `cosine_similarity()`: 余弦相似度计算

## 配置文件说明

### config/config.yaml

主配置文件，包含以下部分：

1. **应用配置** (app): 服务名称、版本、端口等
2. **视频处理配置** (video): 支持格式、帧率、存储路径等
3. **模型配置** (models): CLIP、Whisper、Sentence-BERT、多模态LLM配置
4. **特征融合配置** (feature_fusion): 时间窗口、模态权重等
5. **向量数据库配置** (vector_db): 索引类型、存储路径等
6. **问答配置** (qa): Top-K、超时时间等
7. **数据库配置** (database): PostgreSQL连接信息
8. **Redis配置** (redis): 缓存配置
9. **Celery配置** (celery): 任务队列配置
10. **安全配置** (security): 认证、CORS等
11. **性能配置** (performance): 并发数、GPU设置等
12. **监控配置** (monitoring): 日志、指标收集等

### .env

环境变量文件（不提交到git），包含敏感信息：
- `OPENAI_API_KEY`: OpenAI API密钥
- `DB_USER`, `DB_PASSWORD`: 数据库凭证
- `REDIS_PASSWORD`: Redis密码
- `SECRET_KEY`: 应用密钥

## 开发工具配置

### pytest.ini
- 测试路径配置
- 覆盖率报告设置
- 测试标记定义

### pyproject.toml
- Black代码格式化配置
- isort导入排序配置
- mypy类型检查配置
- 覆盖率报告配置

### .pre-commit-config.yaml
- 代码格式化钩子（black、isort）
- 代码检查钩子（flake8、mypy）
- 通用钩子（trailing-whitespace、check-yaml等）

### Makefile
提供便捷命令：
- `make install`: 安装依赖
- `make dev`: 安装开发依赖
- `make test`: 运行测试
- `make format`: 格式化代码
- `make lint`: 代码检查
- `make clean`: 清理临时文件
- `make run`: 运行应用

## Docker配置

### Dockerfile
- 基于Python 3.10-slim
- 安装FFmpeg和系统依赖
- 复制代码和配置
- 暴露8000端口

### docker-compose.yml
定义服务：
- `app`: FastAPI应用
- `postgres`: PostgreSQL数据库
- `redis`: Redis缓存
- `celery-worker`: Celery后台任务处理器

## 数据流程

1. **视频上传** → `src/main.py` (API端点)
2. **视频预处理** → `src/video_preprocessor/preprocessor.py`
3. **特征提取** → `src/feature_extractor/extractor.py`
4. **特征存储** → `src/vector_db/database.py`
5. **问题提交** → `src/main.py` (API端点)
6. **问题编码** → `src/qa_module/qa_processor.py`
7. **片段检索** → `src/vector_db/database.py`
8. **答案生成** → `src/qa_module/qa_processor.py` (调用多模态LLM)
9. **返回结果** → `src/main.py` (API响应)

## 扩展指南

### 添加新的特征提取器

1. 在 `src/feature_extractor/` 创建新文件
2. 实现特征提取类
3. 在 `extractor.py` 中集成
4. 更新配置文件添加模型配置

### 添加新的向量数据库后端

1. 在 `src/vector_db/` 创建新实现
2. 实现 `VectorDatabase` 接口
3. 在配置文件中添加新类型
4. 更新 `database.py` 支持新后端

### 添加新的API端点

1. 在 `src/main.py` 添加路由
2. 创建对应的请求/响应模型
3. 实现业务逻辑
4. 添加单元测试和集成测试

## 最佳实践

1. **代码风格**: 遵循PEP 8，使用black和isort格式化
2. **类型注解**: 所有函数添加类型注解
3. **文档字符串**: 使用Google风格的docstring
4. **错误处理**: 使用适当的异常类型，提供清晰的错误消息
5. **测试**: 保持高测试覆盖率（目标>85%）
6. **配置**: 敏感信息使用环境变量，不硬编码
7. **日志**: 使用结构化日志，记录关键操作
8. **性能**: 使用异步IO，批处理，缓存等优化性能

## 参考资源

- [FastAPI文档](https://fastapi.tiangolo.com/)
- [PyTorch文档](https://pytorch.org/docs/)
- [Transformers文档](https://huggingface.co/docs/transformers/)
- [FAISS文档](https://github.com/facebookresearch/faiss/wiki)
- [FFmpeg文档](https://ffmpeg.org/documentation.html)
