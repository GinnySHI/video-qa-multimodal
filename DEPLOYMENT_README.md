# 部署快速开始

本文档提供系统部署的快速入门指南。

## 快速部署 (5分钟)

### 1. 克隆代码

```bash
git clone https://github.com/your-org/multimodal-video-qa-system.git
cd multimodal-video-qa-system
```

### 2. 配置环境变量

```bash
# 复制环境变量模板
cp .env.example .env

# 生成安全密钥
bash scripts/generate_secrets.sh

# 编辑 .env 文件，填入以下必需配置:
# - DB_PASSWORD: 数据库密码
# - REDIS_PASSWORD: Redis密码  
# - LLM_API_KEY: OpenAI API密钥
# - JWT_SECRET_KEY: JWT密钥
nano .env
```

### 3. 启动服务

```bash
# 使用Docker Compose启动 (推荐)
docker-compose up -d

# 或使用Makefile
make docker-up

# 查看服务状态
docker-compose ps
```

### 4. 验证部署

```bash
# 健康检查
curl http://localhost:8000/health

# 访问API文档
open http://localhost:8000/docs
```

## 部署选项

### 选项 1: 本地开发环境

适合开发和测试。

```bash
# 安装依赖
pip install -r requirements.txt

# 启动PostgreSQL和Redis
docker-compose up -d postgres redis

# 运行数据库迁移
alembic upgrade head

# 启动API服务器
uvicorn src.main:app --reload

# 启动Celery Worker (新终端)
celery -A src.celery_app worker --loglevel=info
```

### 选项 2: Docker部署 (CPU)

适合小规模生产环境。

```bash
# 一键部署
make deploy

# 或手动部署
docker-compose build
docker-compose up -d

# 查看日志
docker-compose logs -f
```

### 选项 3: Docker部署 (GPU)

适合需要GPU加速的场景。

```bash
# 确保安装nvidia-docker2
sudo apt-get install -y nvidia-docker2
sudo systemctl restart docker

# 部署GPU版本
make deploy-gpu

# 或手动部署
docker-compose -f docker-compose.gpu.yml up -d
```

### 选项 4: Kubernetes部署

适合大规模生产环境。

```bash
# 创建命名空间
kubectl create namespace video-qa-system

# 配置Secrets
kubectl create secret generic app-secrets \
  --from-literal=DB_PASSWORD=your_password \
  --from-literal=REDIS_PASSWORD=your_password \
  --from-literal=LLM_API_KEY=your_api_key \
  -n video-qa-system

# 部署应用
kubectl apply -f k8s/deployment.yaml

# 查看状态
kubectl get pods -n video-qa-system
```

## 服务访问

部署完成后，可以访问以下服务:

| 服务 | 地址 | 说明 |
|------|------|------|
| API文档 | http://localhost:8000/docs | Swagger UI |
| API文档 | http://localhost:8000/redoc | ReDoc |
| 健康检查 | http://localhost:8000/health | 服务健康状态 |
| 系统状态 | http://localhost:8000/system/status | 系统资源监控 |
| Prometheus | http://localhost:9090 | 指标监控 |
| Grafana | http://localhost:3000 | 可视化面板 |

## 常用命令

```bash
# 查看服务状态
make docker-ps

# 查看日志
make docker-logs

# 重启服务
make docker-restart

# 健康检查
make health

# 停止服务
make docker-down

# 清理资源
make clean
```

## 扩展服务

### 水平扩展

```bash
# 扩展API服务到3个实例
docker-compose up -d --scale app=3

# 扩展Celery Worker到5个实例
docker-compose up -d --scale celery-worker=5
```

### Kubernetes自动扩展

系统已配置HPA (Horizontal Pod Autoscaler)，会根据CPU和内存使用率自动扩展:

- API服务: 3-10个副本
- Celery Worker: 2-8个副本

## 监控和日志

### 查看日志

```bash
# 所有服务日志
docker-compose logs -f

# 特定服务日志
docker-compose logs -f app
docker-compose logs -f celery-worker

# Kubernetes日志
kubectl logs -f deployment/fastapi-app -n video-qa-system
```

### 监控指标

访问 Prometheus (http://localhost:9090) 查看指标:

- API请求速率和延迟
- 视频处理性能
- 系统资源使用
- 缓存命中率

访问 Grafana (http://localhost:3000) 查看可视化面板:

- 默认用户名/密码: admin/admin

## 备份和恢复

### 备份

```bash
# 自动备份
make backup

# 手动备份数据库
docker-compose exec postgres pg_dump -U postgres video_qa_db > backup.sql

# 备份向量数据库
tar -czf vector_db_backup.tar.gz data/vector_db/
```

### 恢复

```bash
# 恢复数据库
docker-compose exec -T postgres psql -U postgres video_qa_db < backup.sql

# 恢复向量数据库
tar -xzf vector_db_backup.tar.gz -C data/
```

## 故障排查

### 服务无法启动

```bash
# 查看详细日志
docker-compose logs --tail=100

# 检查端口占用
lsof -i :8000

# 重新构建镜像
docker-compose build --no-cache
docker-compose up -d
```

### 数据库连接失败

```bash
# 检查PostgreSQL状态
docker-compose ps postgres

# 测试连接
docker-compose exec postgres pg_isready

# 重启数据库
docker-compose restart postgres
```

### 内存不足

```bash
# 增加Docker内存限制
# 编辑 docker-compose.yml
deploy:
  resources:
    limits:
      memory: 8G

# 减少并发数
# 编辑 .env
CELERY_CONCURRENCY=2
```

## 性能优化

### 启用GPU加速

```bash
# 使用GPU版本
docker-compose -f docker-compose.gpu.yml up -d

# 验证GPU可用
docker-compose exec app python -c "import torch; print(torch.cuda.is_available())"
```

### 启用缓存

```bash
# 确保Redis正常运行
docker-compose ps redis

# 配置缓存TTL
# 编辑 .env
REDIS_CACHE_TTL_SECONDS=3600
```

### 数据库优化

```bash
# 添加索引
docker-compose exec postgres psql -U postgres -d video_qa_db -c "CREATE INDEX idx_video_status ON videos(status);"

# 清理数据库
docker-compose exec postgres psql -U postgres -d video_qa_db -c "VACUUM ANALYZE;"
```

## 安全建议

1. **修改默认密码**: 所有密码使用强密码
2. **启用HTTPS**: 生产环境必须使用TLS
3. **限制访问**: 配置防火墙规则
4. **定期更新**: 及时更新依赖包
5. **备份数据**: 定期备份重要数据
6. **监控日志**: 定期检查审计日志

## 获取帮助

- **完整文档**: [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md)
- **运维手册**: [docs/OPERATIONS_MANUAL.md](docs/OPERATIONS_MANUAL.md)
- **故障排查**: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)
- **GitHub Issues**: https://github.com/your-org/multimodal-video-qa-system/issues
- **邮件支持**: support@your-domain.com

## 下一步

- 阅读 [API文档](http://localhost:8000/docs) 了解API使用
- 查看 [示例代码](examples/) 学习如何集成
- 配置 [监控告警](docs/OPERATIONS_MANUAL.md#监控和告警)
- 设置 [自动备份](docs/OPERATIONS_MANUAL.md#备份和恢复)
