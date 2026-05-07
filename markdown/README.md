# 多模态视频问答系统

基于大模型的智能视频分析平台，能够理解视频内容（包括视觉帧、音频和字幕）并回答用户提出的自然语言问题。

## 功能特性

- 🎥 支持多种视频格式（MP4、AVI、MOV、MKV）
- 🧠 多模态特征提取（视觉、音频、文本）
- 🔍 高效向量检索
- 💬 自然语言问答
- ⚡ 高性能异步处理
- 🔒 安全的输入验证

## 技术栈

- **后端框架**: FastAPI
- **深度学习**: PyTorch, Transformers
- **视频处理**: FFmpeg, OpenCV
- **向量数据库**: FAISS
- **任务队列**: Celery + Redis
- **数据库**: PostgreSQL

## 项目结构

```
.
├── src/                    # 源代码
│   ├── video_preprocessor/ # 视频预处理模块
│   ├── feature_extractor/  # 特征提取模块
│   ├── vector_db/          # 向量数据库模块
│   ├── qa_module/          # 问答处理模块
│   ├── config.py           # 配置管理
│   └── main.py             # 应用入口
├── tests/                  # 测试代码
├── config/                 # 配置文件
├── data/                   # 数据目录
│   ├── videos/             # 视频存储
│   ├── temp/               # 临时文件
│   └── vector_db/          # 向量数据库存储
├── requirements.txt        # Python依赖
└── README.md               # 项目文档
```

## 快速开始

### 1. 环境准备

```bash
# 创建虚拟环境
python -m venv venv

# 激活虚拟环境
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env 文件，填入实际配置
```

### 3. 配置开发工具

```bash
# 安装pre-commit钩子
pre-commit install
```

### 4. 运行应用

```bash
# 启动FastAPI服务
python -m src.main

# 或使用uvicorn
uvicorn src.main:app --reload
```

应用将在 http://localhost:8000 启动

### 5. 运行测试

```bash
# 运行所有测试
pytest

# 运行测试并生成覆盖率报告
pytest --cov=src --cov-report=html

# 运行特定测试
pytest tests/test_config.py
```

## 开发指南

### 代码格式化

```bash
# 使用black格式化代码
black src/ tests/

# 使用isort排序导入
isort src/ tests/

# 使用flake8检查代码
flake8 src/ tests/
```

### 类型检查

```bash
# 使用mypy进行类型检查
mypy src/
```

## API文档

启动应用后，访问以下地址查看API文档：

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## 配置说明

主要配置文件位于 `config/config.yaml`，包括：

- 应用配置（端口、调试模式等）
- 视频处理配置（支持格式、帧率等）
- 模型配置（CLIP、Whisper、Sentence-BERT等）
- 数据库配置（PostgreSQL、Redis）
- 性能配置（并发数、GPU设置等）

详细配置说明请参考配置文件中的注释。

## 许可证

MIT License

## 贡献

欢迎提交Issue和Pull Request！
