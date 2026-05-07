# 故障排查指南

本文档提供系统常见问题的诊断和解决方案。

## 快速诊断

### 健康检查命令

```bash
# 一键健康检查脚本
bash scripts/health_check.sh

# 或手动检查
curl http://localhost:8000/health
curl http://localhost:8000/system/status
docker-compose ps
```

---

## 服务启动问题

### 问题: Docker容器无法启动

**错误信息**: `Error starting userland proxy: listen tcp4 0.0.0.0:8000: bind: address already in use`

**原因**: 端口被占用

**解决方案**:
```bash
# 查找占用端口的进程
lsof -i :8000
# 或
netstat -tulpn | grep :8000

# 终止进程
kill -9 <PID>

# 或修改端口
# 编辑 docker-compose.yml
ports:
  - "8001:8000"
```

### 问题: 数据库初始化失败

**错误信息**: `relation "videos" does not exist`

**原因**: 数据库未初始化

**解决方案**:
```bash
# 运行数据库迁移
docker-compose exec app alembic upgrade head

# 或重新初始化
docker-compose down -v
docker-compose up -d postgres
sleep 10
docker-compose exec app alembic upgrade head
docker-compose up -d
```

### 问题: 环境变量未加载

**错误信息**: `KeyError: 'DB_PASSWORD'`

**原因**: .env文件不存在或格式错误

**解决方案**:
```bash
# 检查.env文件
cat .env

# 如果不存在，从模板创建
cp .env.example .env

# 编辑并填入实际值
nano .env

# 重启服务
docker-compose restart
```

---

## 连接问题

### 问题: 无法连接数据库

**错误信息**: `could not connect to server: Connection refused`

**诊断步骤**:
```bash
# 1. 检查PostgreSQL是否运行
docker-compose ps postgres

# 2. 检查端口
docker-compose exec postgres pg_isready

# 3. 测试连接
docker-compose exec postgres psql -U postgres -d video_qa_db -c "SELECT 1;"

# 4. 检查网络
docker network ls
docker network inspect video-qa-network
```

**解决方案**:
```bash
# 重启PostgreSQL
docker-compose restart postgres

# 检查配置
echo $DB_HOST $DB_PORT $DB_USER

# 如果是网络问题
docker-compose down
docker-compose up -d
```

### 问题: Redis连接超时

**错误信息**: `redis.exceptions.TimeoutError: Timeout reading from socket`

**诊断步骤**:
```bash
# 1. 检查Redis状态
docker-compose ps redis

# 2. 测试连接
docker-compose exec redis redis-cli ping

# 3. 检查内存
docker-compose exec redis redis-cli info memory
```

**解决方案**:
```bash
# 重启Redis
docker-compose restart redis

# 清理内存
docker-compose exec redis redis-cli FLUSHDB

# 增加超时时间
# 编辑 src/config.py
REDIS_SOCKET_TIMEOUT = 10
```

---

## 性能问题

### 问题: API响应缓慢

**症状**: 请求响应时间 > 5秒

**诊断步骤**:
```bash
# 1. 检查系统资源
docker stats

# 2. 查看慢查询
curl http://localhost:8000/metrics | grep duration

# 3. 检查数据库
docker-compose exec postgres psql -U postgres -c "SELECT query, calls, mean_exec_time FROM pg_stat_statements ORDER BY mean_exec_time DESC LIMIT 10;"

# 4. 检查缓存命中率
docker-compose exec redis redis-cli info stats | grep hit
```

**解决方案**:
```bash
# 1. 增加worker数量
docker-compose up -d --scale app=3

# 2. 启用缓存
# 确保 REDIS_CACHE_TTL_SECONDS > 0

# 3. 优化数据库
docker-compose exec postgres psql -U postgres -d video_qa_db -c "VACUUM ANALYZE;"

# 4. 增加资源
# 编辑 docker-compose.yml
deploy:
  resources:
    limits:
      cpus: '4'
      memory: 8G
```

### 问题: 视频处理超时

**症状**: 视频处理时间 > 60秒

**诊断步骤**:
```bash
# 1. 检查Celery队列
docker-compose exec redis redis-cli llen celery

# 2. 查看worker日志
docker-compose logs celery-worker | grep "Task.*failed"

# 3. 检查GPU使用
nvidia-smi
```

**解决方案**:
```bash
# 1. 增加worker
docker-compose up -d --scale celery-worker=5

# 2. 使用GPU
docker-compose -f docker-compose.gpu.yml up -d

# 3. 降低帧率
# 编辑 .env
VIDEO_FRAME_EXTRACTION_FPS=0.5

# 4. 增加超时时间
# 编辑 src/config.py
CELERY_TASK_TIME_LIMIT = 300
```

---

## 内存问题

### 问题: 内存溢出 (OOM)

**错误信息**: `Killed` 或 `Out of memory`

**诊断步骤**:
```bash
# 1. 检查内存使用
docker stats

# 2. 查看系统日志
dmesg | grep -i "out of memory"

# 3. 检查进程
ps aux --sort=-%mem | head -10
```

**解决方案**:
```bash
# 1. 增加内存限制
# 编辑 docker-compose.yml
deploy:
  resources:
    limits:
      memory: 8G

# 2. 减少并发
celery -A src.celery_app worker --concurrency=2

# 3. 启用swap
sudo fallocate -l 4G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile

# 4. 清理缓存
docker-compose exec redis redis-cli FLUSHDB
```

### 问题: GPU内存不足

**错误信息**: `CUDA out of memory`

**诊断步骤**:
```bash
# 查看GPU内存
nvidia-smi

# 查看进程
nvidia-smi pgrep
```

**解决方案**:
```bash
# 1. 清理GPU缓存
docker-compose exec celery-worker python -c "import torch; torch.cuda.empty_cache()"

# 2. 减少批处理大小
# 编辑配置
BATCH_SIZE=16

# 3. 使用混合精度
# 编辑代码启用 torch.cuda.amp

# 4. 重启GPU worker
docker-compose restart celery-worker
```

---

## 数据问题

### 问题: 视频上传失败

**错误信息**: `413 Request Entity Too Large`

**原因**: 文件大小超过限制

**解决方案**:
```bash
# 1. 增加Nginx限制
# 编辑 config/nginx.conf
client_max_body_size 5G;

# 2. 增加应用限制
# 编辑 .env
VIDEO_MAX_FILE_SIZE_GB=5

# 3. 重启服务
docker-compose restart nginx app
```

### 问题: 向量检索无结果

**症状**: 搜索返回空结果

**诊断步骤**:
```bash
# 1. 检查索引是否存在
ls -lh data/vector_db/

# 2. 检查向量数量
# 通过API查询

# 3. 查看日志
docker-compose logs app | grep "vector"
```

**解决方案**:
```bash
# 1. 重建索引
docker-compose exec app python scripts/rebuild_index.py

# 2. 检查特征提取
# 确保视频处理完成

# 3. 验证向量维度
# 确保查询向量和存储向量维度一致
```

### 问题: 数据库锁等待

**错误信息**: `deadlock detected`

**诊断步骤**:
```bash
# 查看锁信息
docker-compose exec postgres psql -U postgres -d video_qa_db -c "SELECT * FROM pg_locks WHERE NOT granted;"

# 查看活动查询
docker-compose exec postgres psql -U postgres -d video_qa_db -c "SELECT pid, query, state FROM pg_stat_activity WHERE state != 'idle';"
```

**解决方案**:
```bash
# 终止阻塞查询
docker-compose exec postgres psql -U postgres -d video_qa_db -c "SELECT pg_terminate_backend(<pid>);"

# 优化事务
# 减少事务持有时间
# 使用乐观锁代替悲观锁
```

---

## 网络问题

### 问题: 无法访问外部API

**错误信息**: `Connection timeout` 或 `Name resolution failed`

**诊断步骤**:
```bash
# 1. 测试网络连接
docker-compose exec app ping -c 3 api.openai.com

# 2. 测试DNS
docker-compose exec app nslookup api.openai.com

# 3. 检查代理设置
echo $HTTP_PROXY $HTTPS_PROXY
```

**解决方案**:
```bash
# 1. 配置DNS
# 编辑 docker-compose.yml
dns:
  - 8.8.8.8
  - 8.8.4.4

# 2. 配置代理
# 编辑 .env
HTTP_PROXY=http://proxy.example.com:8080
HTTPS_PROXY=http://proxy.example.com:8080

# 3. 检查防火墙
sudo ufw status
sudo iptables -L
```

### 问题: 容器间无法通信

**症状**: 服务间调用失败

**诊断步骤**:
```bash
# 1. 检查网络
docker network ls
docker network inspect video-qa-network

# 2. 测试连接
docker-compose exec app ping postgres
docker-compose exec app telnet postgres 5432
```

**解决方案**:
```bash
# 重建网络
docker-compose down
docker network prune
docker-compose up -d
```

---

## 安全问题

### 问题: 认证失败

**错误信息**: `401 Unauthorized`

**诊断步骤**:
```bash
# 1. 检查JWT配置
echo $JWT_SECRET_KEY

# 2. 验证token
# 使用 jwt.io 解码token

# 3. 查看日志
docker-compose logs app | grep "auth"
```

**解决方案**:
```bash
# 1. 重新生成token
curl -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"user","password":"pass"}'

# 2. 检查密钥
# 确保 JWT_SECRET_KEY 正确配置

# 3. 清理过期token
docker-compose exec redis redis-cli DEL "token:*"
```

### 问题: 速率限制触发

**错误信息**: `429 Too Many Requests`

**原因**: 请求频率超过限制

**解决方案**:
```bash
# 1. 增加限制
# 编辑 .env
RATE_LIMIT_REQUESTS_PER_MINUTE=120

# 2. 清理限制记录
docker-compose exec redis redis-cli DEL "rate_limit:*"

# 3. 使用API密钥
# 为特定用户提供更高限额
```

---

## 日志和调试

### 启用调试模式

```bash
# 编辑 .env
APP_DEBUG=true
LOG_LEVEL=DEBUG

# 重启服务
docker-compose restart app
```

### 查看详细日志

```bash
# 应用日志
docker-compose logs -f --tail=100 app

# Celery日志
docker-compose logs -f --tail=100 celery-worker

# 数据库日志
docker-compose logs -f --tail=100 postgres

# 所有日志
docker-compose logs -f
```

### 进入容器调试

```bash
# 进入应用容器
docker-compose exec app bash

# 进入Python shell
docker-compose exec app python

# 运行测试
docker-compose exec app pytest -v
```

---

## 性能分析

### API性能分析

```bash
# 使用ab (Apache Bench)
ab -n 1000 -c 10 http://localhost:8000/health

# 使用wrk
wrk -t4 -c100 -d30s http://localhost:8000/api/videos

# 查看Prometheus指标
curl http://localhost:8000/metrics
```

### 数据库性能分析

```bash
# 查看慢查询
docker-compose exec postgres psql -U postgres -d video_qa_db -c "SELECT query, calls, total_time, mean_time FROM pg_stat_statements ORDER BY mean_time DESC LIMIT 10;"

# 查看表大小
docker-compose exec postgres psql -U postgres -d video_qa_db -c "SELECT relname, pg_size_pretty(pg_total_relation_size(relid)) FROM pg_catalog.pg_statio_user_tables ORDER BY pg_total_relation_size(relid) DESC;"

# 查看索引使用
docker-compose exec postgres psql -U postgres -d video_qa_db -c "SELECT schemaname, tablename, indexname, idx_scan FROM pg_stat_user_indexes ORDER BY idx_scan;"
```

---

## 获取帮助

### 收集诊断信息

```bash
# 运行诊断脚本
bash scripts/collect_diagnostics.sh

# 生成诊断报告
# 包含: 日志、配置、资源使用、错误信息
```

### 提交问题

提交问题时请包含:

1. **问题描述**: 详细描述问题现象
2. **复现步骤**: 如何触发问题
3. **环境信息**: 操作系统、Docker版本、配置
4. **日志**: 相关错误日志
5. **截图**: 如果适用

### 联系支持

- **GitHub Issues**: https://github.com/your-org/multimodal-video-qa-system/issues
- **邮件**: support@your-domain.com
- **Slack**: #support-video-qa
- **文档**: https://docs.your-domain.com
