#!/bin/bash
# ============================================
# 部署脚本
# 自动化部署流程
# ============================================

set -e

# 颜色定义
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# 配置
ENVIRONMENT=${1:-production}
USE_GPU=${2:-false}

echo -e "${BLUE}=========================================="
echo "部署多模态视频问答系统"
echo "环境: $ENVIRONMENT"
echo "GPU: $USE_GPU"
echo -e "==========================================${NC}"
echo ""

# 1. 检查前置条件
echo -e "${BLUE}[1/8] 检查前置条件...${NC}"
command -v docker >/dev/null 2>&1 || { echo -e "${RED}错误: Docker未安装${NC}"; exit 1; }
command -v docker-compose >/dev/null 2>&1 || { echo -e "${RED}错误: Docker Compose未安装${NC}"; exit 1; }

if [ "$USE_GPU" = "true" ]; then
    command -v nvidia-smi >/dev/null 2>&1 || { echo -e "${RED}错误: NVIDIA驱动未安装${NC}"; exit 1; }
fi

echo -e "${GREEN}✓ 前置条件检查通过${NC}"
echo ""

# 2. 检查环境变量
echo -e "${BLUE}[2/8] 检查环境变量...${NC}"
if [ ! -f .env ]; then
    echo -e "${YELLOW}警告: .env文件不存在，从模板创建...${NC}"
    cp .env.example .env
    echo -e "${YELLOW}请编辑 .env 文件并填入实际配置${NC}"
    exit 1
fi

# 检查必需的环境变量
source .env
required_vars=("DB_PASSWORD" "REDIS_PASSWORD" "LLM_API_KEY" "JWT_SECRET_KEY")
for var in "${required_vars[@]}"; do
    if [ -z "${!var}" ]; then
        echo -e "${RED}错误: 环境变量 $var 未设置${NC}"
        exit 1
    fi
done

echo -e "${GREEN}✓ 环境变量检查通过${NC}"
echo ""

# 3. 备份现有数据
echo -e "${BLUE}[3/8] 备份现有数据...${NC}"
if [ -d "data" ]; then
    BACKUP_DIR="backups/$(date +%Y%m%d_%H%M%S)"
    mkdir -p "$BACKUP_DIR"
    
    # 备份数据库
    if docker-compose ps postgres | grep -q "Up"; then
        echo "备份PostgreSQL..."
        docker-compose exec -T postgres pg_dump -U postgres video_qa_db | gzip > "$BACKUP_DIR/database.sql.gz"
    fi
    
    # 备份向量数据库
    if [ -d "data/vector_db" ]; then
        echo "备份向量数据库..."
        tar -czf "$BACKUP_DIR/vector_db.tar.gz" data/vector_db/
    fi
    
    echo -e "${GREEN}✓ 备份完成: $BACKUP_DIR${NC}"
else
    echo "首次部署，跳过备份"
fi
echo ""

# 4. 拉取最新代码
echo -e "${BLUE}[4/8] 拉取最新代码...${NC}"
if [ -d ".git" ]; then
    git pull origin main
    echo -e "${GREEN}✓ 代码更新完成${NC}"
else
    echo "非Git仓库，跳过"
fi
echo ""

# 5. 构建镜像
echo -e "${BLUE}[5/8] 构建Docker镜像...${NC}"
if [ "$USE_GPU" = "true" ]; then
    docker-compose -f docker-compose.gpu.yml build --no-cache
else
    docker-compose build --no-cache
fi
echo -e "${GREEN}✓ 镜像构建完成${NC}"
echo ""

# 6. 停止旧服务
echo -e "${BLUE}[6/8] 停止旧服务...${NC}"
if [ "$USE_GPU" = "true" ]; then
    docker-compose -f docker-compose.gpu.yml down
else
    docker-compose down
fi
echo -e "${GREEN}✓ 旧服务已停止${NC}"
echo ""

# 7. 启动新服务
echo -e "${BLUE}[7/8] 启动新服务...${NC}"
if [ "$USE_GPU" = "true" ]; then
    docker-compose -f docker-compose.gpu.yml up -d
else
    docker-compose up -d
fi

# 等待服务启动
echo "等待服务启动..."
sleep 10

echo -e "${GREEN}✓ 新服务已启动${NC}"
echo ""

# 8. 健康检查
echo -e "${BLUE}[8/8] 健康检查...${NC}"
max_attempts=30
attempt=0

while [ $attempt -lt $max_attempts ]; do
    if curl -f http://localhost:8000/health > /dev/null 2>&1; then
        echo -e "${GREEN}✓ 服务健康检查通过${NC}"
        break
    fi
    
    attempt=$((attempt + 1))
    echo "等待服务就绪... ($attempt/$max_attempts)"
    sleep 2
done

if [ $attempt -eq $max_attempts ]; then
    echo -e "${RED}错误: 服务启动失败${NC}"
    echo "查看日志:"
    docker-compose logs --tail=50
    exit 1
fi
echo ""

# 显示服务状态
echo -e "${BLUE}=========================================="
echo "部署完成"
echo -e "==========================================${NC}"
echo ""
echo "服务状态:"
docker-compose ps
echo ""
echo "访问地址:"
echo "  - API文档: http://localhost:8000/docs"
echo "  - 健康检查: http://localhost:8000/health"
echo "  - Prometheus: http://localhost:9090"
echo "  - Grafana: http://localhost:3000"
echo ""
echo "查看日志:"
echo "  docker-compose logs -f"
echo ""
echo -e "${GREEN}部署成功！${NC}"
