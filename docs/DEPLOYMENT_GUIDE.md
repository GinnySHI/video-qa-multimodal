# 部署指南 - 多模态视频问答系统

本文档提供系统的完整部署指南，包括本地开发环境、Docker容器化部署和云端生产环境部署。

## 目录

- [系统要求](#系统要求)
- [本地部署](#本地部署)
- [Docker部署](#docker部署)
- [Kubernetes部署](#kubernetes部署)
- [云端部署](#云端部署)
- [环境变量配置](#环境变量配置)
- [故障排查](#故障排查)

---

## 系统要求

### 最低配置

- **CPU**: 4核心
- **内存**: 8GB RAM
- **存储**: 50GB 可用空间
- **操作系统**: Ubuntu 20.04+, macOS 11+, Windows 10+
- **Python**: 3.10+
- **Docker**: 20.10+ (容器化部署)
- **Kubernetes**: 1.24+ (K8s部署)

### 推荐配置

- **CPU**: 8核心+
- **内存**: 16GB+ RAM
- **GPU**: NVIDIA GPU with 8GB+ VRAM (CUDA 11.8+)
- **存储**: 200GB+ SSD
- **网络**: 100Mbps+ 带宽

### 依赖服务

- PostgreSQL 14+
- Redis 6.0+
- FFmpeg 4.4+
- CUDA Toolkit 11.8+ (GPU版本)

---

## 本地部署

### 1. 克隆代码仓库

```bash
git clone https://github.com/your-org/multimodal-video-qa-system.git
cd multimodal-video-qa-system
```

### 2. 创建虚拟环境

```bash
python3.10 -m venv venv
source venv/bin/activate  # Linux/macOS
# 或
venv\Scripts\activate  # Windows
```

### 3. 安装依赖

```bash
# CPU版本
pip install -r requirements.txt

# GPU版本 (需要CUDA)
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
pip install faiss-gpu
pip install -r requirements.txt
```

### 4. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 文件，填入实际配置
```

必需配置:
- `DB_PASSWORD`: 数据库密码
- `REDIS_PASSWORD`: Redis密码
- `LLM_API_KEY`: OpenAI API密钥
- `JWT_SECRET_KEY`: JWT密钥

### 5. 初始化数据库

```bash
# 启动PostgreSQL和Redis
# 方式1: 使用Docker
docker-compose up -d postgres redis

# 方式2: 使用系统服务
sudo systemctl start postgresql redis

# 运行数据库迁移
alembic upgrade head
```

### 6. 启动服务

```bash
# 启动API服务器
uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload

# 启动Celery Worker (新终端)
celery -A src.celery_app worker --loglevel=info --concurrency=4

# 启动Celery Beat (可选，定时任务)
celery -A src.celery_app beat --loglevel=info
```

### 7. 验证部署

```bash
# 健康检查
curl http://localhost:8000/health

# 查看API文档
open http://localhost:8000/docs
```

---

## Docker部署

### 快速启动 (CPU版本)

```bash
# 1. 配置环境变量
cp .env.example .env
# 编辑 .env 文件

# 2. 生成安全密钥
bash scripts/generate_secrets.sh

# 3. 启动所有服务
docker-compose up -d

# 4. 查看日志
docker-compose logs -f

# 5. 检查服务状态
docker-compose ps
```

### GPU版本部署

```bash
# 确保安装了nvidia-docker2
sudo apt-get install -y nvidia-docker2
sudo systemctl restart docker

# 使用GPU配置启动
docker-compose -f docker-compose.gpu.yml up -d
```

### 服务说明

| 服务 | 端口 | 说明 |
|------|------|------|
| app | 8000 | FastAPI应用 |
| postgres | 5432 | PostgreSQL数据库 |
| redis | 6379 | Redis缓存 |
| celery-worker | - | Celery任务队列 |
| nginx | 80, 443 | 负载均衡器 |
| prometheus | 9090 | 监控指标 |
| grafana | 3000 | 可视化面板 |

### 扩展服务

```bash
# 扩展API服务到3个实例
docker-compose up -d --scale app=3

# 扩展Celery Worker到5个实例
docker-compose up -d --scale celery-worker=5
```

### 停止服务

```bash
# 停止所有服务
docker-compose down

# 停止并删除数据卷
docker-compose down -v
```

---

## Kubernetes部署

### 前置条件

- Kubernetes集群 (1.24+)
- kubectl已配置
- Helm 3+ (可选)
- 持久化存储 (PV/PVC)

### 1. 创建命名空间

```bash
kubectl create namespace video-qa-system
```

### 2. 配置Secrets

```bash
# 创建密钥
kubectl create secret generic app-secrets \
  --from-literal=DB_PASSWORD=your_db_password \
  --from-literal=REDIS_PASSWORD=your_redis_password \
  --from-literal=LLM_API_KEY=your_openai_api_key \
  --from-literal=JWT_SECRET_KEY=your_jwt_secret \
  --from-literal=ENCRYPTION_KEY=your_encryption_key \
  -n video-qa-system
```

### 3. 部署应用 (CPU版本)

```bash
# 应用配置
kubectl apply -f k8s/deployment.yaml

# 查看部署状态
kubectl get pods -n video-qa-system
kubectl get svc -n video-qa-system
```

### 4. 部署GPU版本

```bash
# 确保集群有GPU节点
kubectl get nodes -l accelerator=nvidia-gpu

# 部署GPU worker
kubectl apply -f k8s/deployment-gpu.yaml
```

### 5. 配置Ingress

```bash
# 安装Nginx Ingress Controller
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.8.1/deploy/static/provider/cloud/deploy.yaml

# 配置域名和TLS
# 编辑 k8s/deployment.yaml 中的 Ingress 配置
kubectl apply -f k8s/deployment.yaml
```

### 6. 监控部署

```bash
# 查看Pod状态
kubectl get pods -n video-qa-system -w

# 查看日志
kubectl logs -f deployment/fastapi-app -n video-qa-system

# 查看HPA状态
kubectl get hpa -n video-qa-system
```

### 7. 扩展部署

```bash
# 手动扩展
kubectl scale deployment fastapi-app --replicas=5 -n video-qa-system

# HPA会自动扩展 (基于CPU/内存使用率)
# 配置在 k8s/deployment.yaml 中
```

---

## 云端部署

### AWS部署

#### 使用ECS (Elastic Container Service)

```bash
# 1. 构建并推送镜像到ECR
aws ecr create-repository --repository-name video-qa-system
docker build -t video-qa-system .
docker tag video-qa-system:latest <account-id>.dkr.ecr.<region>.amazonaws.com/video-qa-system:latest
aws ecr get-login-password | docker login --username AWS --password-stdin <account-id>.dkr.ecr.<region>.amazonaws.com
docker push <account-id>.dkr.ecr.<region>.amazonaws.com/video-qa-system:latest

# 2. 创建ECS集群
aws ecs create-cluster --cluster-name video-qa-cluster

# 3. 创建任务定义和服务
# 使用AWS Console或CloudFormation模板
```

#### 使用EKS (Elastic Kubernetes Service)

```bash
# 1. 创建EKS集群
eksctl create cluster \
  --name video-qa-cluster \
  --region us-east-1 \
  --nodegroup-name standard-workers \
  --node-type t3.xlarge \
  --nodes 3 \
  --nodes-min 2 \
  --nodes-max 10 \
  --managed

# 2. 配置kubectl
aws eks update-kubeconfig --name video-qa-cluster --region us-east-1

# 3. 部署应用
kubectl apply -f k8s/deployment.yaml
```

### 阿里云部署

#### 使用ACK (容器服务Kubernetes版)

```bash
# 1. 创建ACK集群 (通过控制台)

# 2. 配置kubectl
aliyun cs GET /k8s/<cluster-id>/user_config | kubectl apply -f -

# 3. 部署应用
kubectl apply -f k8s/deployment.yaml
```

### Google Cloud部署

#### 使用GKE (Google Kubernetes Engine)

```bash
# 1. 创建GKE集群
gcloud container clusters create video-qa-cluster \
  --num-nodes=3 \
  --machine-type=n1-standard-4 \
  --region=us-central1

# 2. 配置kubectl
gcloud container clusters get-credentials video-qa-cluster --region=us-central1

# 3. 部署应用
kubectl apply -f k8s/deployment.yaml
```

---

## 环境变量配置

### 核心配置

| 变量名 | 说明 | 默认值 | 必需 |
|--------|------|--------|------|
| `DB_HOST` | 数据库主机 | localhost | 是 |
| `DB_PORT` | 数据库端口 | 5432 | 是 |
| `DB_NAME` | 数据库名称 | video_qa_db | 是 |
| `DB_USER` | 数据库用户 | postgres | 是 |
| `DB_PASSWORD` | 数据库密码 | - | 是 |
| `REDIS_HOST` | Redis主机 | localhost | 是 |
| `REDIS_PORT` | Redis端口 | 6379 | 是 |
| `REDIS_PASSWORD` | Redis密码 | - | 否 |
| `LLM_API_KEY` | OpenAI API密钥 | - | 是 |
| `JWT_SECRET_KEY` | JWT密钥 | - | 是 |

### 模型配置

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `MODEL_DEVICE` | 设备类型 | cuda |
| `MODEL_CLIP_MODEL_NAME` | CLIP模型 | openai/clip-vit-base-patch32 |
| `MODEL_WHISPER_MODEL_NAME` | Whisper模型 | openai/whisper-base |

### 性能配置

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `VIDEO_MAX_FILE_SIZE_GB` | 最大视频大小 | 2 |
| `VIDEO_FRAME_EXTRACTION_FPS` | 帧提取率 | 1 |
| `REDIS_CACHE_TTL_SECONDS` | 缓存过期时间 | 3600 |

### 安全配置

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `ENCRYPTION_KEY` | 加密密钥 | - |
| `CORS_ORIGINS` | 允许的源 | * |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | 速率限制 | 60 |

---

## 故障排查

### 常见问题

#### 1. 数据库连接失败

**症状**: `could not connect to server: Connection refused`

**解决方案**:
```bash
# 检查PostgreSQL是否运行
docker-compose ps postgres
# 或
sudo systemctl status postgresql

# 检查连接配置
echo $DB_HOST $DB_PORT

# 测试连接
psql -h $DB_HOST -U $DB_USER -d $DB_NAME
```

#### 2. Redis连接失败

**症状**: `Error connecting to Redis`

**解决方案**:
```bash
# 检查Redis是否运行
docker-compose ps redis

# 测试连接
redis-cli -h $REDIS_HOST -p $REDIS_PORT ping

# 如果有密码
redis-cli -h $REDIS_HOST -p $REDIS_PORT -a $REDIS_PASSWORD ping
```

#### 3. GPU不可用

**症状**: `CUDA not available`

**解决方案**:
```bash
# 检查NVIDIA驱动
nvidia-smi

# 检查Docker GPU支持
docker run --rm --gpus all nvidia/cuda:11.8.0-base-ubuntu22.04 nvidia-smi

# 重启Docker
sudo systemctl restart docker
```

#### 4. 内存不足

**症状**: `Out of memory` 或 `Killed`

**解决方案**:
```bash
# 增加Docker内存限制
# 编辑 docker-compose.yml
deploy:
  resources:
    limits:
      memory: 8G

# 或减少并发数
celery -A src.celery_app worker --concurrency=2
```

#### 5. 视频处理失败

**症状**: `Video processing failed`

**解决方案**:
```bash
# 检查FFmpeg
ffmpeg -version

# 检查视频文件
ffprobe video.mp4

# 查看详细日志
docker-compose logs celery-worker
```

### 日志查看

```bash
# Docker日志
docker-compose logs -f app
docker-compose logs -f celery-worker

# Kubernetes日志
kubectl logs -f deployment/fastapi-app -n video-qa-system
kubectl logs -f deployment/celery-worker -n video-qa-system

# 本地日志
tail -f logs/app.log
tail -f logs/celery.log
```

### 性能监控

```bash
# 访问Prometheus
open http://localhost:9090

# 访问Grafana
open http://localhost:3000
# 默认用户名/密码: admin/admin

# 查看系统状态
curl http://localhost:8000/system/status
```

### 健康检查

```bash
# API健康检查
curl http://localhost:8000/health

# 数据库健康检查
pg_isready -h localhost -p 5432

# Redis健康检查
redis-cli ping
```

---

## 备份和恢复

### 数据库备份

```bash
# 备份PostgreSQL
docker-compose exec postgres pg_dump -U postgres video_qa_db > backup.sql

# 恢复
docker-compose exec -T postgres psql -U postgres video_qa_db < backup.sql
```

### 向量数据库备份

```bash
# 备份FAISS索引
tar -czf vector_db_backup.tar.gz data/vector_db/

# 恢复
tar -xzf vector_db_backup.tar.gz -C data/
```

### 视频文件备份

```bash
# 同步到S3
aws s3 sync data/videos/ s3://your-bucket/videos/

# 从S3恢复
aws s3 sync s3://your-bucket/videos/ data/videos/
```

---

## 安全最佳实践

1. **使用强密码**: 所有密码至少16字符，包含大小写字母、数字和特殊字符
2. **启用TLS**: 生产环境必须使用HTTPS
3. **定期更新**: 及时更新依赖包和系统补丁
4. **最小权限**: 使用非root用户运行服务
5. **网络隔离**: 使用防火墙和网络策略限制访问
6. **审计日志**: 启用并定期审查审计日志
7. **密钥管理**: 使用密钥管理服务 (AWS KMS, HashiCorp Vault)

---

## 性能优化建议

1. **使用GPU**: 视频处理性能提升10-20倍
2. **启用缓存**: Redis缓存可减少30%+的响应时间
3. **水平扩展**: 根据负载增加API和Worker实例
4. **CDN加速**: 使用CDN分发静态资源和视频
5. **数据库优化**: 添加索引，使用连接池
6. **异步处理**: 长时间任务使用Celery异步处理

---

## 支持和联系

- **文档**: https://docs.your-domain.com
- **问题反馈**: https://github.com/your-org/multimodal-video-qa-system/issues
- **邮件**: support@your-domain.com
