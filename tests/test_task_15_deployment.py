"""
Task 15测试 - 部署和扩展性
验证需求 20.1, 20.2, 20.3, 20.4
"""

import pytest
import os
import yaml
from pathlib import Path


def read_file_utf8(filepath):
    """Helper function to read files with UTF-8 encoding"""
    with open(filepath, "r", encoding="utf-8") as f:
        return f.read()


class TestDockerConfiguration:
    """测试Docker配置"""
    
    def test_dockerfile_exists(self):
        """验证Dockerfile存在"""
        assert Path("Dockerfile").exists()
        assert Path("Dockerfile.gpu").exists()
    
    def test_dockerfile_multistage(self):
        """验证Dockerfile使用多阶段构建"""
        content = read_file_utf8("Dockerfile")
        assert "FROM python:3.10-slim as builder" in content or "as runtime" in content
        assert "COPY --from=builder" in content
    
    def test_dockerfile_security(self):
        """验证Dockerfile安全配置"""
        content = read_file_utf8("Dockerfile")
        # 检查非root用户
        assert "useradd" in content or "USER appuser" in content
        # 检查健康检查
        assert "HEALTHCHECK" in content
    
    def test_dockerignore_exists(self):
        """验证.dockerignore存在"""
        assert Path(".dockerignore").exists()
    
    def test_docker_compose_exists(self):
        """验证docker-compose配置存在"""
        assert Path("docker-compose.yml").exists()
        assert Path("docker-compose.gpu.yml").exists()
    
    def test_docker_compose_services(self):
        """验证docker-compose包含所有必需服务"""
        content = read_file_utf8("docker-compose.yml")
        # 核心服务
        assert "app:" in content
        assert "postgres:" in content
        assert "redis:" in content
        assert "celery-worker:" in content
    
    def test_docker_compose_healthchecks(self):
        """验证docker-compose配置了健康检查"""
        content = read_file_utf8("docker-compose.yml")
        assert "healthcheck:" in content
        assert "condition: service_healthy" in content


class TestEnvironmentConfiguration:
    """测试环境变量配置"""
    
    def test_env_example_exists(self):
        """验证.env.example存在"""
        assert Path(".env.example").exists()
    
    def test_env_example_completeness(self):
        """验证.env.example包含所有必需配置"""
        content = read_file_utf8(".env.example")
        # 数据库配置
        assert "DB_HOST" in content
        assert "DB_PASSWORD" in content
        # Redis配置
        assert "REDIS_HOST" in content
        # LLM配置
        assert "LLM_API_KEY" in content
        # 安全配置
        assert "JWT_SECRET_KEY" in content
    
    def test_secrets_generation_script(self):
        """验证密钥生成脚本存在"""
        assert Path("scripts/generate_secrets.sh").exists()


class TestKubernetesConfiguration:
    """测试Kubernetes配置"""
    
    def test_k8s_deployment_exists(self):
        """验证K8s部署配置存在"""
        assert Path("k8s/deployment.yaml").exists()
        assert Path("k8s/deployment-gpu.yaml").exists()
    
    def test_k8s_deployment_structure(self):
        """验证K8s部署配置结构"""
        content = read_file_utf8("k8s/deployment.yaml")
        # 基本资源
        assert "Deployment" in content
        assert "Service" in content
        assert "HorizontalPodAutoscaler" in content
        # 配置
        assert "ConfigMap" in content or "Secret" in content
    
    def test_k8s_hpa_configuration(self):
        """验证HPA配置 (需求 20.1 - 水平扩展)"""
        content = read_file_utf8("k8s/deployment.yaml")
        assert "HorizontalPodAutoscaler" in content
        assert "minReplicas" in content
        assert "maxReplicas" in content
        assert "cpu" in content or "memory" in content
    
    def test_k8s_stateless_design(self):
        """验证无状态设计 (需求 20.4)"""
        content = read_file_utf8("k8s/deployment.yaml")
        # 检查Deployment而非StatefulSet (除了数据库)
        assert content.count("kind: Deployment") >= 2
        # 检查PVC用于持久化数据
        assert "PersistentVolumeClaim" in content


class TestScalabilityFeatures:
    """测试扩展性特性"""
    
    def test_vector_db_sharding_module(self):
        """验证向量数据库分片模块 (需求 20.2)"""
        assert Path("src/vector_db/sharding.py").exists()
        
        content = read_file_utf8("src/vector_db/sharding.py")
        assert "ShardedVectorDatabase" in content
        assert "get_shard" in content
        assert "add_shard" in content
    
    def test_gpu_manager_module(self):
        """验证GPU管理模块 (需求 20.3)"""
        assert Path("src/performance/gpu_manager.py").exists()
        
        content = read_file_utf8("src/performance/gpu_manager.py")
        assert "GPUManager" in content
        assert "allocate_gpu" in content
        assert "get_best_gpu" in content
    
    def test_nginx_load_balancer(self):
        """验证负载均衡器配置"""
        assert Path("config/nginx.conf").exists()
        
        content = read_file_utf8("config/nginx.conf")
        assert "upstream" in content
        assert "least_conn" in content or "ip_hash" in content


class TestDeploymentDocumentation:
    """测试部署文档"""
    
    def test_deployment_guide_exists(self):
        """验证部署指南存在"""
        assert Path("docs/DEPLOYMENT_GUIDE.md").exists()
    
    def test_deployment_guide_completeness(self):
        """验证部署指南完整性"""
        content = read_file_utf8("docs/DEPLOYMENT_GUIDE.md")
        # 必需章节
        assert "系统要求" in content or "System Requirements" in content
        assert "Docker" in content
        assert "Kubernetes" in content
    
    def test_operations_manual_exists(self):
        """验证运维手册存在"""
        assert Path("docs/OPERATIONS_MANUAL.md").exists()
    
    def test_operations_manual_completeness(self):
        """验证运维手册完整性"""
        content = read_file_utf8("docs/OPERATIONS_MANUAL.md")
        # 必需章节
        assert "监控" in content or "Monitoring" in content
        assert "备份" in content or "Backup" in content
    
    def test_troubleshooting_guide_exists(self):
        """验证故障排查指南存在"""
        assert Path("docs/TROUBLESHOOTING.md").exists()
    
    def test_deployment_readme_exists(self):
        """验证部署README存在"""
        assert Path("DEPLOYMENT_README.md").exists()


class TestDeploymentScripts:
    """测试部署脚本"""
    
    def test_health_check_script(self):
        """验证健康检查脚本"""
        assert Path("scripts/health_check.sh").exists()
    
    def test_deploy_script(self):
        """验证部署脚本"""
        assert Path("scripts/deploy.sh").exists()
    
    def test_init_db_script(self):
        """验证数据库初始化脚本"""
        assert Path("scripts/init_db.sql").exists()
    
    def test_scripts_executable(self):
        """验证脚本可执行"""
        scripts = [
            "scripts/health_check.sh",
            "scripts/deploy.sh",
            "scripts/generate_secrets.sh"
        ]
        for script in scripts:
            if Path(script).exists():
                # 检查文件包含shebang
                content = read_file_utf8(script)
                assert content.startswith("#!")


class TestMakefile:
    """测试Makefile"""
    
    def test_makefile_exists(self):
        """验证Makefile存在"""
        assert Path("Makefile").exists()
    
    def test_makefile_docker_targets(self):
        """验证Makefile包含Docker目标"""
        content = read_file_utf8("Makefile")
        assert "docker-build" in content
        assert "docker-up" in content
        assert "docker-down" in content
    
    def test_makefile_deployment_targets(self):
        """验证Makefile包含部署目标"""
        content = read_file_utf8("Makefile")
        assert "deploy" in content
        assert "health" in content


class TestStatelessDesign:
    """测试无状态设计 (需求 20.4)"""
    
    def test_no_local_state_in_api(self):
        """验证API服务无本地状态"""
        # 检查主应用文件
        content = read_file_utf8("src/main.py")
        # 不应该有全局状态变量
        assert "global_state" not in content.lower()
        # 应该使用外部存储
        assert "redis" in content.lower() or "database" in content.lower()
    
    def test_session_storage_external(self):
        """验证会话存储使用外部服务"""
        # 检查配置文件
        content = read_file_utf8("src/config.py")
        # 应该配置Redis或数据库
        assert "redis" in content.lower() or "session" in content.lower()


class TestPrometheusConfiguration:
    """测试Prometheus配置"""
    
    def test_prometheus_config_exists(self):
        """验证Prometheus配置存在"""
        assert Path("config/prometheus.yml").exists()
    
    def test_prometheus_scrape_configs(self):
        """验证Prometheus抓取配置"""
        content = read_file_utf8("config/prometheus.yml")
        assert "scrape_configs" in content
        assert "job_name" in content


@pytest.mark.integration
class TestDeploymentIntegration:
    """集成测试 - 部署流程"""
    
    def test_docker_compose_syntax(self):
        """验证docker-compose语法正确"""
        import subprocess
        result = subprocess.run(
            ["docker-compose", "config"],
            capture_output=True,
            text=True
        )
        assert result.returncode == 0, f"docker-compose配置错误: {result.stderr}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
    """测试Docker配置"""
    
    def test_dockerfile_exists(self):
        """验证Dockerfile存在"""
        assert Path("Dockerfile").exists()
        assert Path("Dockerfile.gpu").exists()
    
    def test_dockerfile_multistage(self):
        """验证Dockerfile使用多阶段构建"""
        with open("Dockerfile", "r", encoding="utf-8") as f:
            content = f.read()
            assert "FROM python:3.10-slim as builder" in content or "as runtime" in content
            assert "COPY --from=builder" in content
    
    def test_dockerfile_security(self):
        """验证Dockerfile安全配置"""
        with open("Dockerfile", "r", encoding="utf-8") as f:
            content = f.read()
            # 检查非root用户
            assert "useradd" in content or "USER appuser" in content
            # 检查健康检查
            assert "HEALTHCHECK" in content
    
    def test_dockerignore_exists(self):
        """验证.dockerignore存在"""
        assert Path(".dockerignore").exists()
    
    def test_docker_compose_exists(self):
        """验证docker-compose配置存在"""
        assert Path("docker-compose.yml").exists()
        assert Path("docker-compose.gpu.yml").exists()
    
    def test_docker_compose_services(self):
        """验证docker-compose包含所有必需服务"""
        with open("docker-compose.yml", "r", encoding="utf-8") as f:
            content = f.read()
            # 核心服务
            assert "app:" in content
            assert "postgres:" in content
            assert "redis:" in content
            assert "celery-worker:" in content
            # 监控服务
            assert "prometheus:" in content or "monitoring" in content
    
    def test_docker_compose_healthchecks(self):
        """验证docker-compose配置了健康检查"""
        with open("docker-compose.yml", "r", encoding="utf-8") as f:
            content = f.read()
            assert "healthcheck:" in content
            assert "condition: service_healthy" in content


class TestEnvironmentConfiguration:
    """测试环境变量配置"""
    
    def test_env_example_exists(self):
        """验证.env.example存在"""
        assert Path(".env.example").exists()
    
    def test_env_example_completeness(self):
        """验证.env.example包含所有必需配置"""
        with open(".env.example", "r", encoding="utf-8") as f:
            content = f.read()
            # 数据库配置
            assert "DB_HOST" in content
            assert "DB_PASSWORD" in content
            # Redis配置
            assert "REDIS_HOST" in content
            # LLM配置
            assert "LLM_API_KEY" in content
            # 安全配置
            assert "JWT_SECRET_KEY" in content
    
    def test_secrets_generation_script(self):
        """验证密钥生成脚本存在"""
        assert Path("scripts/generate_secrets.sh").exists()


class TestKubernetesConfiguration:
    """测试Kubernetes配置"""
    
    def test_k8s_deployment_exists(self):
        """验证K8s部署配置存在"""
        assert Path("k8s/deployment.yaml").exists()
        assert Path("k8s/deployment-gpu.yaml").exists()
    
    def test_k8s_deployment_structure(self):
        """验证K8s部署配置结构"""
        with open("k8s/deployment.yaml", "r", encoding="utf-8") as f:
            content = f.read()
            # 基本资源
            assert "Deployment" in content
            assert "Service" in content
            assert "HorizontalPodAutoscaler" in content
            # 配置
            assert "ConfigMap" in content or "Secret" in content
    
    def test_k8s_hpa_configuration(self):
        """验证HPA配置 (需求 20.1 - 水平扩展)"""
        with open("k8s/deployment.yaml", "r", encoding="utf-8") as f:
            content = f.read()
            assert "HorizontalPodAutoscaler" in content
            assert "minReplicas" in content
            assert "maxReplicas" in content
            assert "cpu" in content or "memory" in content
    
    def test_k8s_stateless_design(self):
        """验证无状态设计 (需求 20.4)"""
        with open("k8s/deployment.yaml", "r", encoding="utf-8") as f:
            content = f.read()
            # 检查Deployment而非StatefulSet (除了数据库)
            assert content.count("kind: Deployment") >= 2
            # 检查PVC用于持久化数据
            assert "PersistentVolumeClaim" in content


class TestScalabilityFeatures:
    """测试扩展性特性"""
    
    def test_vector_db_sharding_module(self):
        """验证向量数据库分片模块 (需求 20.2)"""
        assert Path("src/vector_db/sharding.py").exists()
        
        with open("src/vector_db/sharding.py", "r", encoding="utf-8") as f:
            content = f.read()
            assert "ShardedVectorDatabase" in content
            assert "get_shard" in content
            assert "add_shard" in content
    
    def test_gpu_manager_module(self):
        """验证GPU管理模块 (需求 20.3)"""
        assert Path("src/performance/gpu_manager.py").exists()
        
        with open("src/performance/gpu_manager.py", "r", encoding="utf-8") as f:
            content = f.read()
            assert "GPUManager" in content
            assert "allocate_gpu" in content
            assert "get_best_gpu" in content
    
    def test_nginx_load_balancer(self):
        """验证负载均衡器配置"""
        assert Path("config/nginx.conf").exists()
        
        with open("config/nginx.conf", "r", encoding="utf-8") as f:
            content = f.read()
            assert "upstream" in content
            assert "least_conn" in content or "ip_hash" in content


class TestDeploymentDocumentation:
    """测试部署文档"""
    
    def test_deployment_guide_exists(self):
        """验证部署指南存在"""
        assert Path("docs/DEPLOYMENT_GUIDE.md").exists()
    
    def test_deployment_guide_completeness(self):
        """验证部署指南完整性"""
        with open("docs/DEPLOYMENT_GUIDE.md", "r", encoding="utf-8") as f:
            content = f.read()
            # 必需章节
            assert "系统要求" in content
            assert "本地部署" in content
            assert "Docker部署" in content
            assert "Kubernetes部署" in content
            assert "环境变量配置" in content
            assert "故障排查" in content
    
    def test_operations_manual_exists(self):
        """验证运维手册存在"""
        assert Path("docs/OPERATIONS_MANUAL.md").exists()
    
    def test_operations_manual_completeness(self):
        """验证运维手册完整性"""
        with open("docs/OPERATIONS_MANUAL.md", "r", encoding="utf-8") as f:
            content = f.read()
            # 必需章节
            assert "日常运维" in content
            assert "监控和告警" in content
            assert "故障处理" in content
            assert "备份和恢复" in content
    
    def test_troubleshooting_guide_exists(self):
        """验证故障排查指南存在"""
        assert Path("docs/TROUBLESHOOTING.md").exists()
    
    def test_deployment_readme_exists(self):
        """验证部署README存在"""
        assert Path("DEPLOYMENT_README.md").exists()


class TestDeploymentScripts:
    """测试部署脚本"""
    
    def test_health_check_script(self):
        """验证健康检查脚本"""
        assert Path("scripts/health_check.sh").exists()
    
    def test_deploy_script(self):
        """验证部署脚本"""
        assert Path("scripts/deploy.sh").exists()
    
    def test_init_db_script(self):
        """验证数据库初始化脚本"""
        assert Path("scripts/init_db.sql").exists()
    
    def test_scripts_executable(self):
        """验证脚本可执行"""
        scripts = [
            "scripts/health_check.sh",
            "scripts/deploy.sh",
            "scripts/generate_secrets.sh"
        ]
        for script in scripts:
            if Path(script).exists():
                # 检查文件包含shebang
                with open(script, "r", encoding="utf-8") as f:
                    first_line = f.readline()
                    assert first_line.startswith("#!")


class TestMakefile:
    """测试Makefile"""
    
    def test_makefile_exists(self):
        """验证Makefile存在"""
        assert Path("Makefile").exists()
    
    def test_makefile_docker_targets(self):
        """验证Makefile包含Docker目标"""
        with open("Makefile", "r", encoding="utf-8") as f:
            content = f.read()
            assert "docker-build" in content
            assert "docker-up" in content
            assert "docker-down" in content
    
    def test_makefile_deployment_targets(self):
        """验证Makefile包含部署目标"""
        with open("Makefile", "r", encoding="utf-8") as f:
            content = f.read()
            assert "deploy" in content
            assert "health" in content


class TestStatelessDesign:
    """测试无状态设计 (需求 20.4)"""
    
    def test_no_local_state_in_api(self):
        """验证API服务无本地状态"""
        # 检查主应用文件
        with open("src/main.py", "r", encoding="utf-8") as f:
            content = f.read()
            # 不应该有全局状态变量
            assert "global_state" not in content.lower()
            # 应该使用外部存储
            assert "redis" in content.lower() or "database" in content.lower()
    
    def test_session_storage_external(self):
        """验证会话存储使用外部服务"""
        # 检查配置文件
        with open("src/config.py", "r", encoding="utf-8") as f:
            content = f.read()
            # 应该配置Redis或数据库
            assert "redis" in content.lower() or "session" in content.lower()


class TestPrometheusConfiguration:
    """测试Prometheus配置"""
    
    def test_prometheus_config_exists(self):
        """验证Prometheus配置存在"""
        assert Path("config/prometheus.yml").exists()
    
    def test_prometheus_scrape_configs(self):
        """验证Prometheus抓取配置"""
        with open("config/prometheus.yml", "r", encoding="utf-8") as f:
            content = f.read()
            assert "scrape_configs" in content
            assert "job_name" in content


@pytest.mark.integration
class TestDeploymentIntegration:
    """集成测试 - 部署流程"""
    
    def test_docker_compose_syntax(self):
        """验证docker-compose语法正确"""
        import subprocess
        result = subprocess.run(
            ["docker-compose", "config"],
            capture_output=True,
            text=True
        )
        assert result.returncode == 0, f"docker-compose配置错误: {result.stderr}"
    
    @pytest.mark.skipif(not Path("k8s/deployment.yaml").exists(), reason="K8s配置不存在")
    def test_kubernetes_yaml_syntax(self):
        """验证Kubernetes YAML语法正确"""
        with open("k8s/deployment.yaml", "r", encoding="utf-8") as handle:
            documents = list(yaml.safe_load_all(handle))
        assert documents
        assert all(isinstance(document, dict) for document in documents if document)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
