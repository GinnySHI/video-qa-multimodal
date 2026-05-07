# 运维手册 - 多模态视频问答系统

本手册为系统运维人员提供日常运维、监控、故障处理和维护指南。

## 目录

- [日常运维](#日常运维)
- [监控和告警](#监控和告警)
- [故障处理](#故障处理)
- [性能调优](#性能调优)
- [扩容和缩容](#扩容和缩容)
- [备份和恢复](#备份和恢复)
- [安全维护](#安全维护)

---

## 日常运维

### 每日检查清单

- [ ] 检查所有服务健康状态
- [ ] 查看系统资源使用情况 (CPU, 内存, 磁盘)
- [ ] 检查错误日志
- [ ] 验证备份任务执行
- [ ] 查看监控告警
- [ ] 检查API响应时间

### 服务健康检查

```bash
# 检查所有服务状态
docker-compose ps

# 或 Kubernetes
kubectl get pods -n video-qa-system

# API健康检查
curl http://localhost:8000/health

# 系统状态
curl http://localhost:8000/system/status
```

### 日志管理

#### 查看实时日志

```bash
# Docker
docker-compose logs -f --tail=100 app
docker-compose logs -f --tail=100 celery-worker

# Kubernetes
kubectl logs -f deployment/fastapi-app -n video-qa-system --tail=100
```

#### 日志轮转配置

```bash
# 配置logrotate
sudo nano /etc/logrotate.d/video-qa-system

# 内容:
/app/logs/*.log {
    daily
    rotate 30
    compress
    delaycompress
    notifempty
    create 0640 appuser appuser
    sharedscripts
    postrotate
        docker-compose restart app
    endscript
}
```

#### 日志分析

```bash
# 查找错误
grep -i error logs/app.log | tail -20

# 统计API调用
grep "POST /api" logs/app.log | wc -l

# 查看慢查询
grep "duration > 1000" logs/app.log
```

### 资源监控

#### 系统资源

```bash
# CPU和内存使用
docker stats

# 磁盘使用
df -h
du -sh data/*

# 网络连接
netstat -an | grep :8000
```

#### 数据库监控

```bash
# PostgreSQL连接数
docker-compose exec postgres psql -U postgres -c "SELECT count(*) FROM pg_stat_activity;"

# 数据库大小
docker-compose exec postgres psql -U postgres -c "SELECT pg_size_pretty(pg_database_size('video_qa_db'));"

# 慢查询
docker-compose exec postgres psql -U postgres -c "SELECT query, calls, total_time FROM pg_stat_statements ORDER BY total_time DESC LIMIT 10;"
```

#### Redis监控

```bash
# Redis信息
docker-compose exec redis redis-cli info

# 内存使用
docker-compose exec redis redis-cli info memory

# 缓存命中率
docker-compose exec redis redis-cli info stats | grep hit
```

---

## 监控和告警

### Prometheus指标

访问 http://localhost:9090 查看Prometheus指标

#### 关键指标

| 指标名称 | 说明 | 告警阈值 |
|---------|------|---------|
| `http_requests_total` | API请求总数 | - |
| `http_request_duration_seconds` | 请求延迟 | P95 > 5s |
| `video_processing_duration_seconds` | 视频处理时间 | > 60s |
| `vector_search_duration_seconds` | 向量检索时间 | > 0.1s |
| `celery_task_queue_length` | 任务队列长度 | > 100 |
| `system_cpu_usage_percent` | CPU使用率 | > 80% |
| `system_memory_usage_percent` | 内存使用率 | > 85% |
| `system_disk_usage_percent` | 磁盘使用率 | > 90% |

#### 查询示例

```promql
# API请求速率 (QPS)
rate(http_requests_total[5m])

# P95延迟
histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m]))

# 错误率
rate(http_requests_total{status=~"5.."}[5m]) / rate(http_requests_total[5m])

# 缓存命中率
rate(cache_hits_total[5m]) / (rate(cache_hits_total[5m]) + rate(cache_misses_total[5m]))
```

### Grafana仪表板

访问 http://localhost:3000 (默认用户名/密码: admin/admin)

#### 推荐仪表板

1. **系统概览**: CPU, 内存, 磁盘, 网络
2. **API性能**: QPS, 延迟, 错误率
3. **视频处理**: 处理时间, 队列长度, 成功率
4. **数据库**: 连接数, 查询时间, 慢查询
5. **缓存**: 命中率, 内存使用, 键数量

### 告警配置

#### Prometheus告警规则

编辑 `config/prometheus.yml`:

```yaml
groups:
  - name: video_qa_alerts
    interval: 30s
    rules:
      # API响应时间告警
      - alert: HighAPILatency
        expr: histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m])) > 5
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "API响应时间过高"
          description: "P95延迟 {{ $value }}s 超过5秒"
      
      # 错误率告警
      - alert: HighErrorRate
        expr: rate(http_requests_total{status=~"5.."}[5m]) / rate(http_requests_total[5m]) > 0.05
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "API错误率过高"
          description: "错误率 {{ $value | humanizePercentage }} 超过5%"
      
      # CPU使用率告警
      - alert: HighCPUUsage
        expr: system_cpu_usage_percent > 80
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "CPU使用率过高"
          description: "CPU使用率 {{ $value }}% 超过80%"
      
      # 内存使用率告警
      - alert: HighMemoryUsage
        expr: system_memory_usage_percent > 85
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "内存使用率过高"
          description: "内存使用率 {{ $value }}% 超过85%"
      
      # 磁盘使用率告警
      - alert: HighDiskUsage
        expr: system_disk_usage_percent > 90
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "磁盘使用率过高"
          description: "磁盘使用率 {{ $value }}% 超过90%"
      
      # 任务队列积压告警
      - alert: HighTaskQueueLength
        expr: celery_task_queue_length > 100
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "任务队列积压"
          description: "队列长度 {{ $value }} 超过100"
```

#### 告警通知

配置Alertmanager发送告警通知:

```yaml
# config/alertmanager.yml
global:
  resolve_timeout: 5m

route:
  group_by: ['alertname', 'severity']
  group_wait: 10s
  group_interval: 10s
  repeat_interval: 12h
  receiver: 'default'

receivers:
  - name: 'default'
    email_configs:
      - to: 'ops@your-domain.com'
        from: 'alertmanager@your-domain.com'
        smarthost: 'smtp.gmail.com:587'
        auth_username: 'your-email@gmail.com'
        auth_password: 'your-app-password'
    
    slack_configs:
      - api_url: 'https://hooks.slack.com/services/YOUR/SLACK/WEBHOOK'
        channel: '#alerts'
        title: '{{ .GroupLabels.alertname }}'
        text: '{{ range .Alerts }}{{ .Annotations.description }}{{ end }}'
```

---

## 故障处理

### 故障分类

#### P0 - 紧急故障 (立即处理)

- 服务完全不可用
- 数据丢失风险
- 安全漏洞

#### P1 - 高优先级 (1小时内)

- 部分功能不可用
- 性能严重下降
- 影响多数用户

#### P2 - 中优先级 (4小时内)

- 非核心功能异常
- 性能轻微下降
- 影响少数用户

#### P3 - 低优先级 (24小时内)

- 界面问题
- 日志错误
- 优化建议

### 常见故障处理

#### 1. 服务无响应

**症状**: API请求超时或无响应

**诊断步骤**:
```bash
# 1. 检查服务状态
docker-compose ps
kubectl get pods -n video-qa-system

# 2. 查看日志
docker-compose logs --tail=50 app

# 3. 检查资源使用
docker stats
top

# 4. 检查网络连接
netstat -an | grep :8000
curl -v http://localhost:8000/health
```

**解决方案**:
```bash
# 重启服务
docker-compose restart app

# 或 Kubernetes
kubectl rollout restart deployment/fastapi-app -n video-qa-system

# 如果资源不足，扩容
docker-compose up -d --scale app=3
```

#### 2. 数据库连接池耗尽

**症状**: `FATAL: remaining connection slots are reserved`

**诊断步骤**:
```bash
# 查看当前连接数
docker-compose exec postgres psql -U postgres -c "SELECT count(*) FROM pg_stat_activity;"

# 查看最大连接数
docker-compose exec postgres psql -U postgres -c "SHOW max_connections;"
```

**解决方案**:
```bash
# 1. 临时增加连接数
docker-compose exec postgres psql -U postgres -c "ALTER SYSTEM SET max_connections = 200;"
docker-compose restart postgres

# 2. 优化应用连接池配置
# 编辑 src/config.py
# pool_size = 10
# max_overflow = 20

# 3. 关闭空闲连接
docker-compose exec postgres psql -U postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE state = 'idle' AND state_change < now() - interval '10 minutes';"
```

#### 3. Redis内存不足

**症状**: `OOM command not allowed when used memory > 'maxmemory'`

**诊断步骤**:
```bash
# 查看内存使用
docker-compose exec redis redis-cli info memory

# 查看键数量
docker-compose exec redis redis-cli dbsize
```

**解决方案**:
```bash
# 1. 清理过期键
docker-compose exec redis redis-cli --scan --pattern "cache:*" | xargs docker-compose exec redis redis-cli del

# 2. 增加内存限制
# 编辑 docker-compose.yml
deploy:
  resources:
    limits:
      memory: 2G

# 3. 配置淘汰策略
docker-compose exec redis redis-cli config set maxmemory-policy allkeys-lru
```

#### 4. Celery任务积压

**症状**: 任务队列长度持续增长

**诊断步骤**:
```bash
# 查看队列长度
docker-compose exec redis redis-cli llen celery

# 查看worker状态
docker-compose exec celery-worker celery -A src.celery_app inspect active
```

**解决方案**:
```bash
# 1. 增加worker数量
docker-compose up -d --scale celery-worker=5

# 2. 增加并发数
docker-compose exec celery-worker celery -A src.celery_app control pool_grow 2

# 3. 清理失败任务
docker-compose exec redis redis-cli del celery-task-meta-*
```

#### 5. GPU内存溢出

**症状**: `CUDA out of memory`

**诊断步骤**:
```bash
# 查看GPU使用
nvidia-smi

# 查看进程
nvidia-smi pgrep
```

**解决方案**:
```bash
# 1. 重启GPU worker
docker-compose restart celery-worker

# 2. 减少批处理大小
# 编辑配置文件，减少 batch_size

# 3. 清理GPU缓存
docker-compose exec celery-worker python -c "import torch; torch.cuda.empty_cache()"
```

---

## 性能调优

### API性能优化

#### 1. 启用响应压缩

```python
# src/main.py
from fastapi.middleware.gzip import GZipMiddleware
app.add_middleware(GZipMiddleware, minimum_size=1000)
```

#### 2. 优化数据库查询

```python
# 添加索引
CREATE INDEX idx_video_status ON videos(status);
CREATE INDEX idx_video_created_at ON videos(created_at);

# 使用连接池
# src/database/connection.py
engine = create_engine(
    DATABASE_URL,
    pool_size=20,
    max_overflow=40,
    pool_pre_ping=True
)
```

#### 3. 缓存优化

```python
# 增加缓存TTL
REDIS_CACHE_TTL_SECONDS=7200

# 预热缓存
python scripts/warm_cache.py
```

### 视频处理优化

#### 1. 调整帧提取率

```bash
# 降低FPS减少处理时间
VIDEO_FRAME_EXTRACTION_FPS=0.5
```

#### 2. 使用GPU加速

```bash
# 启用GPU
MODEL_DEVICE=cuda

# 使用GPU版本的Docker镜像
docker-compose -f docker-compose.gpu.yml up -d
```

#### 3. 批处理优化

```python
# 增加批处理大小
BATCH_SIZE=32
```

### 向量检索优化

#### 1. 使用GPU FAISS

```python
# 使用GPU索引
import faiss
index = faiss.index_cpu_to_gpu(res, 0, index)
```

#### 2. 索引优化

```python
# 使用IVF索引
nlist = 100
quantizer = faiss.IndexFlatL2(dimension)
index = faiss.IndexIVFFlat(quantizer, dimension, nlist)
```

---

## 扩容和缩容

### 水平扩展

#### Docker Compose

```bash
# 扩展API服务
docker-compose up -d --scale app=5

# 扩展Worker
docker-compose up -d --scale celery-worker=10
```

#### Kubernetes

```bash
# 手动扩展
kubectl scale deployment fastapi-app --replicas=10 -n video-qa-system

# 自动扩展 (HPA)
kubectl autoscale deployment fastapi-app --min=3 --max=20 --cpu-percent=70 -n video-qa-system
```

### 垂直扩展

#### 增加资源限制

```yaml
# docker-compose.yml
deploy:
  resources:
    limits:
      cpus: '4'
      memory: 8G
```

### 数据库扩展

#### 读写分离

```python
# 配置主从复制
# master: write operations
# slave: read operations
```

#### 分片

```python
# 使用分片向量数据库
from src.vector_db.sharding import get_sharded_database
db = get_sharded_database()
```

---

## 备份和恢复

### 自动备份脚本

```bash
#!/bin/bash
# scripts/backup.sh

BACKUP_DIR="/backups/$(date +%Y%m%d)"
mkdir -p $BACKUP_DIR

# 备份数据库
docker-compose exec -T postgres pg_dump -U postgres video_qa_db | gzip > $BACKUP_DIR/database.sql.gz

# 备份Redis
docker-compose exec redis redis-cli BGSAVE
docker cp $(docker-compose ps -q redis):/data/dump.rdb $BACKUP_DIR/redis.rdb

# 备份向量数据库
tar -czf $BACKUP_DIR/vector_db.tar.gz data/vector_db/

# 备份配置
tar -czf $BACKUP_DIR/config.tar.gz config/ .env

# 上传到S3
aws s3 sync $BACKUP_DIR s3://your-backup-bucket/$(date +%Y%m%d)/

# 清理30天前的备份
find /backups -type d -mtime +30 -exec rm -rf {} \;
```

### 定时备份

```bash
# 添加到crontab
crontab -e

# 每天凌晨2点备份
0 2 * * * /app/scripts/backup.sh >> /var/log/backup.log 2>&1
```

### 恢复流程

```bash
# 1. 停止服务
docker-compose down

# 2. 恢复数据库
gunzip < backup/database.sql.gz | docker-compose exec -T postgres psql -U postgres video_qa_db

# 3. 恢复Redis
docker cp backup/redis.rdb $(docker-compose ps -q redis):/data/dump.rdb

# 4. 恢复向量数据库
tar -xzf backup/vector_db.tar.gz -C data/

# 5. 启动服务
docker-compose up -d
```

---

## 安全维护

### 定期安全检查

```bash
# 1. 更新系统包
sudo apt update && sudo apt upgrade -y

# 2. 更新Docker镜像
docker-compose pull
docker-compose up -d

# 3. 扫描漏洞
docker scan video-qa-system:latest

# 4. 检查密码强度
# 确保所有密码符合安全要求

# 5. 审查访问日志
grep "401\|403" logs/app.log
```

### 密钥轮换

```bash
# 1. 生成新密钥
bash scripts/generate_secrets.sh

# 2. 更新环境变量
nano .env

# 3. 重启服务
docker-compose restart

# 4. 验证
curl http://localhost:8000/health
```

### 审计日志

```bash
# 查看审计日志
tail -f logs/audit.log

# 分析异常访问
grep "SECURITY" logs/audit.log | grep -v "SUCCESS"
```

---

## 联系和支持

- **紧急联系**: ops-oncall@your-domain.com
- **工单系统**: https://tickets.your-domain.com
- **文档**: https://docs.your-domain.com
- **Slack**: #ops-video-qa
