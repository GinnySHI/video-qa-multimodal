#!/bin/bash
# ============================================
# 健康检查脚本
# 检查所有服务的健康状态
# ============================================

set -e

echo "=========================================="
echo "系统健康检查"
echo "=========================================="
echo ""

# 颜色定义
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 检查函数
check_service() {
    local service_name=$1
    local check_command=$2
    
    echo -n "检查 $service_name... "
    if eval "$check_command" > /dev/null 2>&1; then
        echo -e "${GREEN}✓ 正常${NC}"
        return 0
    else
        echo -e "${RED}✗ 异常${NC}"
        return 1
    fi
}

# 检查Docker服务
echo "=== Docker服务 ==="
check_service "Docker" "docker ps"
check_service "Docker Compose" "docker-compose ps"
echo ""

# 检查容器状态
echo "=== 容器状态 ==="
docker-compose ps
echo ""

# 检查API服务
echo "=== API服务 ==="
check_service "API健康检查" "curl -f http://localhost:8000/health"
check_service "API文档" "curl -f http://localhost:8000/docs"
echo ""

# 检查数据库
echo "=== 数据库 ==="
check_service "PostgreSQL" "docker-compose exec -T postgres pg_isready"
check_service "Redis" "docker-compose exec -T redis redis-cli ping"
echo ""

# 检查资源使用
echo "=== 资源使用 ==="
echo "CPU和内存:"
docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"
echo ""

echo "磁盘使用:"
df -h | grep -E "Filesystem|/dev/"
echo ""

# 检查日志错误
echo "=== 最近错误 ==="
echo "应用错误 (最近10条):"
docker-compose logs --tail=100 app 2>&1 | grep -i error | tail -10 || echo "无错误"
echo ""

echo "Worker错误 (最近10条):"
docker-compose logs --tail=100 celery-worker 2>&1 | grep -i error | tail -10 || echo "无错误"
echo ""

# 检查网络连接
echo "=== 网络连接 ==="
check_service "外部网络" "ping -c 1 8.8.8.8"
check_service "DNS解析" "nslookup google.com"
echo ""

# 总结
echo "=========================================="
echo "健康检查完成"
echo "=========================================="
