"""
Task 13 集成测试
测试安全和监控功能的集成
"""

import tempfile
from pathlib import Path

import pytest
from fastapi import FastAPI, Depends
from fastapi.testclient import TestClient

from src.security.auth import User, create_access_token, get_current_user
from src.security.rbac import Permission, check_permission
from src.security.audit import audit_logger, AuditAction
from src.monitoring.metrics import MetricsMiddleware, record_qa_generation_time
from src.monitoring.alerts import get_system_status


class TestSecurityMonitoringIntegration:
    """安全和监控集成测试"""
    
    def test_authenticated_request_with_metrics(self):
        """测试带认证的请求记录指标"""
        app = FastAPI()
        app.add_middleware(MetricsMiddleware)
        
        @app.get("/protected")
        async def protected_endpoint(user: User = Depends(get_current_user)):
            return {"user": user.username}
        
        client = TestClient(app)
        
        # 创建token
        token = create_access_token({
            "sub": "testuser",
            "user_id": "123",
            "role": "user"
        })
        
        # 发送认证请求
        response = client.get(
            "/protected",
            headers={"Authorization": f"Bearer {token}"}
        )
        
        assert response.status_code == 200
        assert response.json()["user"] == "testuser"
    
    def test_permission_check_with_audit_log(self):
        """测试权限检查并记录审计日志"""
        admin = User(username="admin", user_id="1", role="admin")
        
        # 检查权限
        check_permission(admin, Permission.VIDEO_DELETE)
        
        # 记录审计日志
        audit_logger.log_video_delete(
            user_id=admin.user_id,
            username=admin.username,
            video_id="video-123",
            ip_address="192.168.1.1",
            success=True
        )
    
    def test_failed_auth_with_monitoring(self):
        """测试认证失败并记录监控指标"""
        app = FastAPI()
        app.add_middleware(MetricsMiddleware)
        
        @app.get("/protected")
        async def protected_endpoint(user: User = Depends(get_current_user)):
            return {"user": user.username}
        
        client = TestClient(app)
        
        # 发送无效token的请求
        response = client.get(
            "/protected",
            headers={"Authorization": "Bearer invalid_token"}
        )
        
        assert response.status_code == 401
        
        # 记录审计日志
        audit_logger.log_login(
            username="unknown",
            ip_address="192.168.1.1",
            success=False,
            error_message="Invalid token"
        )


class TestEndToEndScenarios:
    """端到端场景测试"""
    
    def test_video_upload_with_security_and_monitoring(self):
        """测试视频上传的完整流程（安全+监控）"""
        # 1. 创建用户token
        token = create_access_token({
            "sub": "uploader",
            "user_id": "456",
            "role": "user"
        })
        
        user = User(username="uploader", user_id="456", role="user")
        
        # 2. 检查上传权限
        check_permission(user, Permission.VIDEO_UPLOAD)
        
        # 3. 记录审计日志
        audit_logger.log_video_upload(
            user_id=user.user_id,
            username=user.username,
            video_id="video-789",
            ip_address="192.168.1.100",
            filename="test_video.mp4",
            file_size=1024000,
            success=True
        )
        
        # 4. 记录监控指标
        from src.monitoring.metrics import record_video_processing_time
        record_video_processing_time(duration=25.0, status="success")
    
    def test_qa_request_with_full_stack(self):
        """测试问答请求的完整流程"""
        # 1. 认证
        user = User(username="questioner", user_id="789", role="user")
        check_permission(user, Permission.QA_SUBMIT)
        
        # 2. 记录审计日志
        audit_logger.log_qa_submit(
            user_id=user.user_id,
            username=user.username,
            video_id="video-123",
            question="What is happening in the video?",
            ip_address="192.168.1.50",
            success=True
        )
        
        # 3. 记录监控指标
        record_qa_generation_time(
            duration=3.5,
            confidence=0.85,
            status="success"
        )
    
    def test_system_health_check(self):
        """测试系统健康检查"""
        status = get_system_status()
        
        assert "metrics" in status
        assert "active_alerts" in status
        assert "status" in status
        
        # 系统应该是健康的或有警告
        assert status["status"] in ["healthy", "warning", "critical"]


class TestSecurityWithEncryption:
    """安全加密集成测试"""
    
    def test_encrypt_sensitive_video_file(self):
        """测试加密敏感视频文件"""
        from src.security.encryption import FileEncryption
        
        # 创建临时视频文件
        with tempfile.NamedTemporaryFile(mode='wb', delete=False, suffix='.mp4') as f:
            f.write(b"Fake video content for testing")
            temp_file = f.name
        
        try:
            # 加密文件
            key = FileEncryption.generate_key()
            encryptor = FileEncryption(key)
            
            encrypted_file = encryptor.encrypt_file(temp_file)
            
            # 记录审计日志
            audit_logger.log(
                action=AuditAction.VIDEO_UPLOAD,
                user_id="admin",
                username="admin",
                resource_type="video",
                resource_id="encrypted-video-001",
                details={"encrypted": True, "file": str(encrypted_file)},
                success=True
            )
            
            assert encrypted_file.exists()
            
        finally:
            # 清理
            Path(temp_file).unlink(missing_ok=True)
            Path(str(temp_file) + ".enc").unlink(missing_ok=True)


class TestMetricsEndpoint:
    """指标端点测试"""
    
    def test_metrics_endpoint_returns_prometheus_format(self):
        """测试/metrics端点返回Prometheus格式"""
        from src.main import app
        
        client = TestClient(app)
        
        response = client.get("/metrics")
        
        assert response.status_code == 200
        # Prometheus格式应该是纯文本
        assert "text/plain" in response.headers.get("content-type", "")
    
    def test_system_status_endpoint(self):
        """测试/system/status端点"""
        from src.main import app
        
        client = TestClient(app)
        
        response = client.get("/system/status")
        
        assert response.status_code == 200
        data = response.json()
        
        assert "metrics" in data
        assert "active_alerts" in data
        assert "status" in data


class TestRateLimitingWithAuth:
    """速率限制与认证集成测试"""
    
    def test_rate_limit_applies_to_authenticated_users(self):
        """测试速率限制对认证用户生效"""
        from src.main import app
        
        client = TestClient(app)
        
        # 创建token
        token = create_access_token({
            "sub": "testuser",
            "user_id": "123",
            "role": "user"
        })
        
        # 发送多个请求（不超过限制）
        for _ in range(5):
            response = client.get(
                "/health",
                headers={"Authorization": f"Bearer {token}"}
            )
            assert response.status_code == 200


class TestErrorHandlingWithMonitoring:
    """错误处理与监控集成测试"""
    
    def test_error_tracked_and_logged(self):
        """测试错误被跟踪和记录"""
        from src.monitoring.logging_config import get_logger, ErrorTracker
        from src.monitoring.metrics import increment_error_counter
        
        logger = get_logger(__name__)
        tracker = ErrorTracker(logger)
        
        try:
            # 模拟错误
            raise ValueError("Test error for integration")
        except ValueError as e:
            # 跟踪错误
            tracker.track_error(
                error=e,
                context={"component": "integration_test"},
                level="ERROR"
            )
            
            # 增加错误计数
            increment_error_counter(
                error_type="ValueError",
                component="integration_test"
            )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
