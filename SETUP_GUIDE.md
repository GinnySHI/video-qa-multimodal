# 项目设置指南

本文档提供详细的项目初始化和环境配置步骤。

## 前置要求

- Python 3.10 或更高版本
- pip (Python包管理器)
- FFmpeg (用于视频处理)
- PostgreSQL 14+ (可选，用于生产环境)
- Redis 6.0+ (可选，用于缓存和任务队列)

## 安装步骤

### 1. 克隆或下载项目

```bash
# 如果使用git
git clone <repository-url>
cd multimodal-video-qa-system
```

### 2. 创建虚拟环境

**Windows:**
```bash
python -m venv venv
venv\Scripts\activate
```

**Linux/Mac:**
```bash
python -m venv venv
source venv/bin/activate
```

### 3. 升级pip

```bash
python -m pip install --upgrade pip
```

### 4. 安装依赖

```bash
# 安装所有依赖
pip install -r requirements.txt

# 或使用setup.py
pip install -e .
```

### 5. 配置环境变量

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑.env文件，填入以下配置：
# - OPENAI_API_KEY: OpenAI API密钥（用于多模态大模型）
# - DB_USER: 数据库用户名
# - DB_PASSWORD: 数据库密码
# - REDIS_PASSWORD: Redis密码
# - SECRET_KEY: 应用密钥（可使用 openssl rand -hex 32 生成）
```

### 6. 安装FFmpeg

**Windows:**
1. 从 https://ffmpeg.org/download.html 下载FFmpeg
2. 解压并添加到系统PATH

**Linux (Ubuntu/Debian):**
```bash
sudo apt-get update
sudo apt-get install ffmpeg
```

**Mac:**
```bash
brew install ffmpeg
```

### 7. 配置开发工具（可选）

```bash
# 安装pre-commit钩子
pre-commit install

# 首次运行pre-commit
pre-commit run --all-files
```

### 8. 创建数据目录

```bash
# 创建必要的数据目录
mkdir -p data/videos data/temp data/vector_db logs
```

### 9. 验证安装

```bash
# 运行测试
pytest

# 启动应用
python -m src.main
```

访问 http://localhost:8000 查看API文档

## Docker部署（推荐用于生产环境）

### 使用Docker Compose

```bash
# 构建并启动所有服务
docker-compose up -d

# 查看日志
docker-compose logs -f

# 停止服务
docker-compose down
```

这将启动以下服务：
- FastAPI应用 (端口 8000)
- PostgreSQL数据库 (端口 5432)
- Redis缓存 (端口 6379)
- Celery Worker (后台任务处理)

## 常见问题

### 1. 依赖安装失败

**问题**: pip安装某些包失败

**解决方案**:
```bash
# 升级pip和setuptools
pip install --upgrade pip setuptools wheel

# 如果是编译错误，安装构建工具
# Windows: 安装 Visual Studio Build Tools
# Linux: sudo apt-get install build-essential python3-dev
```

### 2. FFmpeg未找到

**问题**: 运行时提示找不到FFmpeg

**解决方案**:
- 确保FFmpeg已安装并在系统PATH中
- 测试: `ffmpeg -version`

### 3. GPU支持

**问题**: 想使用GPU加速

**解决方案**:
```bash
# 卸载CPU版本的PyTorch
pip uninstall torch

# 安装GPU版本（CUDA 11.8示例）
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118

# 安装GPU版本的FAISS
pip uninstall faiss-cpu
pip install faiss-gpu
```

### 4. 内存不足

**问题**: 处理大视频时内存不足

**解决方案**:
- 在 `config/config.yaml` 中调整 `video.max_frames_per_video`
- 降低 `video.frame_extraction_fps`
- 使用流式处理模式

## 开发工作流

### 代码格式化

```bash
# 格式化所有代码
make format

# 或手动运行
black src/ tests/
isort src/ tests/
```

### 代码检查

```bash
# 运行所有检查
make lint

# 或分别运行
flake8 src/ tests/
mypy src/
```

### 运行测试

```bash
# 运行所有测试
make test

# 运行特定测试文件
pytest tests/test_config.py

# 运行并生成覆盖率报告
pytest --cov=src --cov-report=html
```

### 启动开发服务器

```bash
# 使用Makefile
make run

# 或直接使用uvicorn（支持热重载）
uvicorn src.main:app --reload
```

## 下一步

1. 查看 [README.md](README.md) 了解项目概述
2. 查看 [config/config.yaml](config/config.yaml) 了解配置选项
3. 访问 http://localhost:8000/docs 查看API文档
4. 开始实现各个模块的功能

## 技术支持

如有问题，请查看：
- 项目文档
- API文档 (http://localhost:8000/docs)
- 提交Issue到项目仓库
