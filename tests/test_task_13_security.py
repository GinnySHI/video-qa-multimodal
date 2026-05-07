"""
Task 13.1 安全功能测试
测试JWT认证、RBAC、文件加密和审计日志
"""

import os
import tempfile
from pathlib import Path

import pytest
from fastapi import HTTPException

from src.security.auth import (
    create_access_token,
    verify_token,
    get_password_hash,
    verify_password,
    User,
)
from src.security.rbac import (
    Permission,
    Role,
    get_role_permissions,
    has_permission,
    check_permission,
)
from src.security.encryption import FileEncryption
from src.security.audit import AuditLogger, AuditAction, AuditLevel


class TestJWTAuthentication:
    """JWT认证测试 (需求 15.3)"""
    
    def test_create_access_token(self):
        """测试创建访问令牌"""
        data = {
            "sub": "testuser",
            "user_id": "123",
            "role": "user"
        }
        
        token = create_access_token(data)
        
        assert token is not None
        assert isinstance(token, str)
        assert len(token) > 0
    
    def test_verify_token_valid(self):
        """测试验证有效令牌"""
        data = {
            "sub": "testuser",
            "user_id": "123",
            "role": "user"
        }
        
        token = create_access_token(data)
        token_data = verify_token(token)
        
        assert token_data.username == "testuser"
        assert token_data.user_id == "123"
        assert token_data.role == "user"
    
    def test_verify_token_invalid(self):
        """测试验证无效令牌"""
        invalid_token = "invalid.token.here"
        
        with pytest.raises(HTTPException) as exc_info:
            verify_token(invalid_token)
        
        assert exc_info.value.status_code == 401
    
    def test_password_hashing(self):
        """测试密码哈希"""
        password = "SecurePassword123!"
        
        hashed = get_password_hash(password)
        
        assert hashed != password
        assert verify_password(password, hashed)
        assert not verify_password("WrongPassword", hashed)


class TestRBAC:
    """RBAC权限控制测试 (需求 15.4)"""
    
    def test_admin_has_all_permissions(self):
        """测试管理员拥有所有权限"""
        admin = User(username="admin", user_id="1", role="admin")
        
        assert has_permission(admin, Permission.VIDEO_UPLOAD)
        assert has_permission(admin, Permission.VIDEO_DELETE)
        assert has_permission(admin, Permission.SYSTEM_ADMIN)
        assert has_permission(admin, Permission.USER_MANAGE)
    
    def test_user_has_limited_permissions(self):
        """测试普通用户权限受限"""
        user = User(username="user", user_id="2", role="user")
        
        assert has_permission(user, Permission.VIDEO_UPLOAD)
        assert has_permission(user, Permission.QA_SUBMIT)
        assert not has_permission(user, Permission.SYSTEM_ADMIN)
        assert not has_permission(user, Permission.USER_MANAGE)
    
    def test_viewer_read_only(self):
        """测试查看者只有读权限"""
        viewer = User(username="viewer", user_id="3", role="viewer")
        
        assert has_permission(viewer, Permission.VIDEO_VIEW)
        assert has_permission(viewer, Permission.QA_VIEW)
        assert not has_permission(viewer, Permission.VIDEO_UPLOAD)
        assert not has_permission(viewer, Permission.VIDEO_DELETE)
    
    def test_check_permission_success(self):
        """测试权限检查通过"""
        admin = User(username="admin", user_id="1", role="admin")
        
        # 不应抛出异常
        check_permission(admin, Permission.VIDEO_DELETE)
    
    def test_check_permission_failure(self):
        """测试权限检查失败"""
        viewer = User(username="viewer", user_id="3", role="viewer")
        
        with pytest.raises(HTTPException) as exc_info:
            check_permission(viewer, Permission.VIDEO_DELETE)
        
        assert exc_info.value.status_code == 403
    
    def test_get_role_permissions(self):
        """测试获取角色权限列表"""
        admin_perms = get_role_permissions("admin")
        user_perms = get_role_permissions("user")
        
        assert len(admin_perms) > len(user_perms)
        assert Permission.SYSTEM_ADMIN in admin_perms
        assert Permission.SYSTEM_ADMIN not in user_perms


class TestFileEncryption:
    """文件加密测试 (需求 15.1)"""
    
    def test_generate_key(self):
        """测试生成加密密钥"""
        key = FileEncryption.generate_key()
        
        assert key is not None
        assert isinstance(key, bytes)
        assert len(key) > 0
    
    def test_encrypt_decrypt_file(self):
        """测试文件加密和解密"""
        # 创建临时文件
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.txt') as f:
            f.write("This is a test file with sensitive data.")
            temp_file = f.name
        
        try:
            # 生成密钥并创建加密器
            key = FileEncryption.generate_key()
            encryptor = FileEncryption(key)
            
            # 加密文件
            encrypted_file = encryptor.encrypt_file(temp_file)
            assert encrypted_file.exists()
            assert encrypted_file.suffix == ".enc"
            
            # 读取加密文件内容
            with open(encrypted_file, 'rb') as f:
                encrypted_content = f.read()
            
            # 确保内容已加密（不等于原始内容）
            with open(temp_file, 'rb') as f:
                original_content = f.read()
            assert encrypted_content != original_content
            
            # 解密文件
            decrypted_file = encryptor.decrypt_file(encrypted_file)
            assert decrypted_file.exists()
            
            # 验证解密后的内容
            with open(decrypted_file, 'r') as f:
                decrypted_content = f.read()
            assert decrypted_content == "This is a test file with sensitive data."
            
        finally:
            # 清理临时文件
            Path(temp_file).unlink(missing_ok=True)
            Path(str(temp_file) + ".enc").unlink(missing_ok=True)
            Path(str(temp_file) + ".enc").with_suffix("").unlink(missing_ok=True)
    
    def test_encrypt_decrypt_bytes(self):
        """测试字节数据加密和解密"""
        key = FileEncryption.generate_key()
        encryptor = FileEncryption(key)
        
        original_data = b"Sensitive binary data"
        
        # 加密
        encrypted_data = encryptor.encrypt_bytes(original_data)
        assert encrypted_data != original_data
        
        # 解密
        decrypted_data = encryptor.decrypt_bytes(encrypted_data)
        assert decrypted_data == original_data
    
    def test_decrypt_with_wrong_key(self):
        """测试使用错误密钥解密"""
        key1 = FileEncryption.generate_key()
        key2 = FileEncryption.generate_key()
        
        encryptor1 = FileEncryption(key1)
        encryptor2 = FileEncryption(key2)
        
        data = b"Secret data"
        encrypted = encryptor1.encrypt_bytes(data)
        
        # 使用错误的密钥解密应该失败
        with pytest.raises(Exception):
            encryptor2.decrypt_bytes(encrypted)


class TestAuditLogging:
    """审计日志测试 (需求 15.5)"""
    
    def test_audit_logger_initialization(self):
        """测试审计日志记录器初始化"""
        logger = AuditLogger()
        assert logger is not None
        assert logger.audit_logger is not None
    
    def test_log_video_upload(self):
        """测试记录视频上传操作"""
        logger = AuditLogger()
        
        # 不应抛出异常
        logger.log_video_upload(
            user_id="123",
            username="testuser",
            video_id="video-456",
            ip_address="192.168.1.1",
            filename="test.mp4",
            file_size=1024000,
            success=True
        )
    
    def test_log_video_delete(self):
        """测试记录视频删除操作"""
        logger = AuditLogger()
        
        logger.log_video_delete(
            user_id="123",
            username="testuser",
            video_id="video-456",
            ip_address="192.168.1.1",
            success=True
        )
    
    def test_log_qa_submit(self):
        """测试记录问答提交操作"""
        logger = AuditLogger()
        
        logger.log_qa_submit(
            user_id="123",
            username="testuser",
            video_id="video-456",
            question="What is happening in the video?",
            ip_address="192.168.1.1",
            success=True
        )
    
    def test_log_login_success(self):
        """测试记录成功登录"""
        logger = AuditLogger()
        
        logger.log_login(
            username="testuser",
            ip_address="192.168.1.1",
            success=True
        )
    
    def test_log_login_failure(self):
        """测试记录失败登录"""
        logger = AuditLogger()
        
        logger.log_login(
            username="testuser",
            ip_address="192.168.1.1",
            success=False,
            error_message="Invalid password"
        )
    
    def test_log_with_details(self):
        """测试记录带详细信息的日志"""
        logger = AuditLogger()
        
        logger.log(
            action=AuditAction.SYSTEM_CONFIG_CHANGE,
            user_id="admin-1",
            username="admin",
            ip_address="192.168.1.100",
            details={
                "config_key": "max_file_size",
                "old_value": "2GB",
                "new_value": "5GB"
            },
            success=True,
            level=AuditLevel.WARNING
        )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
