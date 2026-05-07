# ============================================
# 多阶段构建 - Stage 1: 构建依赖
# ============================================
FROM python:3.10-slim as builder

# 设置工作目录
WORKDIR /app

# 换用国内镜像源
RUN sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list.d/debian.sources 2>/dev/null || \
    sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list 2>/dev/null || true

# 安装构建依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    make \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖文件
COPY requirements.txt .

# 创建虚拟环境并安装依赖
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN pip install --no-cache-dir --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple && \
    pip install --no-cache-dir -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# ============================================
# Stage 2: 运行时镜像
# ============================================
FROM python:3.10-slim as runtime

# 设置工作目录
WORKDIR /app

# 换用国内镜像源（解决国内网络问题）
RUN sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list.d/debian.sources 2>/dev/null || \
    sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list 2>/dev/null || true

# 安装运行时系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libgomp1 \
    curl \
    gosu \
    && rm -rf /var/lib/apt/lists/*

# 从builder阶段复制虚拟环境
COPY --from=builder /opt/venv /opt/venv

# 设置环境变量
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app

# 创建非root用户
RUN groupadd -r appuser && useradd -r -g appuser -m -d /home/appuser appuser

# 创建数据目录并设置权限
RUN mkdir -p data/videos data/temp data/vector_db logs \
    /home/appuser/.cache/huggingface \
    /home/appuser/.cache/torch && \
    chown -R appuser:appuser /app /home/appuser && \
    chmod -R 755 /home/appuser/.cache

# 复制应用代码
COPY --chown=appuser:appuser . .

# 复制并设置entrypoint（以root运行，内部切换到appuser）
RUN chmod +x /app/docker-entrypoint.sh

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# 暴露端口
EXPOSE 8000

ENTRYPOINT ["/app/docker-entrypoint.sh"]
# 启动命令
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
