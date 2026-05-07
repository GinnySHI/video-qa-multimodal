.PHONY: help install dev test format lint clean run

help:
	@echo "可用命令:"
	@echo "  make install    - 安装生产依赖"
	@echo "  make dev        - 安装开发依赖"
	@echo "  make test       - 运行测试"
	@echo "  make format     - 格式化代码"
	@echo "  make lint       - 代码检查"
	@echo "  make clean      - 清理临时文件"
	@echo "  make run        - 运行应用"

install:
	pip install -r requirements.txt

dev: install
	pre-commit install

test:
	pytest -v --cov=src --cov-report=html --cov-report=term-missing

format:
	black src/ tests/
	isort src/ tests/

lint:
	flake8 src/ tests/
	mypy src/

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} +
	rm -rf .pytest_cache
	rm -rf .coverage
	rm -rf htmlcov
	rm -rf dist
	rm -rf build

run:
	python -m src.main

# ============================================
# Docker操作
# ============================================

docker-build: ## 构建Docker镜像
	docker-compose build

docker-build-gpu: ## 构建GPU版本Docker镜像
	docker-compose -f docker-compose.gpu.yml build

docker-up: ## 启动Docker服务
	docker-compose up -d
	@echo "服务已启动，访问 http://localhost:8000/docs"

docker-up-gpu: ## 启动GPU版本Docker服务
	docker-compose -f docker-compose.gpu.yml up -d

docker-down: ## 停止Docker服务
	docker-compose down

docker-restart: ## 重启Docker服务
	docker-compose restart

docker-logs: ## 查看Docker日志
	docker-compose logs -f --tail=100

docker-ps: ## 查看Docker服务状态
	docker-compose ps

# ============================================
# 部署操作
# ============================================

deploy: ## 部署到生产环境
	bash scripts/deploy.sh production

deploy-gpu: ## 部署GPU版本
	bash scripts/deploy.sh production true

health: ## 健康检查
	bash scripts/health_check.sh

secrets: ## 生成安全密钥
	bash scripts/generate_secrets.sh

# ============================================
# 数据库操作
# ============================================

db-migrate: ## 运行数据库迁移
	alembic upgrade head

db-rollback: ## 回滚数据库迁移
	alembic downgrade -1

db-shell: ## 进入数据库Shell
	docker-compose exec postgres psql -U postgres -d video_qa_db

# ============================================
# Kubernetes操作
# ============================================

k8s-deploy: ## 部署到Kubernetes
	kubectl apply -f k8s/deployment.yaml

k8s-deploy-gpu: ## 部署GPU版本到Kubernetes
	kubectl apply -f k8s/deployment-gpu.yaml

k8s-status: ## 查看Kubernetes状态
	kubectl get pods -n video-qa-system

k8s-logs: ## 查看Kubernetes日志
	kubectl logs -f deployment/fastapi-app -n video-qa-system

k8s-delete: ## 删除Kubernetes部署
	kubectl delete -f k8s/deployment.yaml
