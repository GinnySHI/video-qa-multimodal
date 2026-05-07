"""
审计日志模块 - Task 13.1
记录所有敏感操作的审计日志 (需求 15.5)
"""

import logging
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Optional

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class AuditAction(str, Enum):
    """审计操作类型"""
    # 认证操作
    LOGIN = "auth.login"
    LOGOUT = "auth.logout"
    TOKEN_REFRESH = "auth.token_refresh"
    
    # 视频操作
    VIDEO_UPLOAD = "video.upload"
    VIDEO_VIEW = "video.view"
    VIDEO_DELETE = "video.delete"
    VIDEO_DOWNLOAD = "video.download"
    
    # 问答操作
    QA_SUBMIT = "qa.submit"
    QA_VIEW = "qa.view"
    
    # 用户管理
    USER_CREATE = "user.create"
    USER_UPDATE = "user.update"
    USER_DELETE = "user.delete"
    USER_ROLE_CHANGE = "user.role_change"
    
    # 系统操作
    SYSTEM_CONFIG_CHANGE = "system.config_change"
    SYSTEM_SHUTDOWN = "system.shutdown"


class AuditLevel(str, Enum):
    """审计级别"""
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class AuditLog(BaseModel):
    """审计日志模型"""
    timestamp: datetime
    action: AuditAction
    level: AuditLevel
    user_id: Optional[str] = None
    username: Optional[str] = None
    ip_address: Optional[str] = None
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None
    details: Optional[Dict[str, Any]] = None
    success: bool = True
    error_message: Optional[str] = None


class AuditLogger:
    """
    审计日志记录器
    记录所有敏感操作
    """
    
    def __init__(self):
        """初始化审计日志记录器"""
        # 创建专门的审计日志logger
        self.audit_logger = logging.getLogger("audit")
        self.audit_logger.setLevel(logging.INFO)
        
        # 如果没有handler，添加一个
        if not self.audit_logger.handlers:
            # 确保日志目录存在
            log_dir = Path("logs")
            log_dir.mkdir(exist_ok=True)
            
            handler = logging.FileHandler("logs/audit.log")
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            )
            handler.setFormatter(formatter)
            self.audit_logger.addHandler(handler)
    
    def log(
        self,
        action: AuditAction,
        user_id: Optional[str] = None,
        username: Optional[str] = None,
        ip_address: Optional[str] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        success: bool = True,
        error_message: Optional[str] = None,
        level: AuditLevel = AuditLevel.INFO
    ) -> None:
        """
        记录审计日志
        
        Args:
            action: 操作类型
            user_id: 用户ID
            username: 用户名
            ip_address: IP地址
            resource_type: 资源类型
            resource_id: 资源ID
            details: 详细信息
            success: 操作是否成功
            error_message: 错误消息
            level: 日志级别
        """
        audit_log = AuditLog(
            timestamp=datetime.utcnow(),
            action=action,
            level=level,
            user_id=user_id,
            username=username,
            ip_address=ip_address,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            success=success,
            error_message=error_message
        )
        
        # 格式化日志消息
        log_message = self._format_log(audit_log)
        
        # 根据级别记录日志
        if level == AuditLevel.INFO:
            self.audit_logger.info(log_message)
        elif level == AuditLevel.WARNING:
            self.audit_logger.warning(log_message)
        elif level == AuditLevel.ERROR:
            self.audit_logger.error(log_message)
        elif level == AuditLevel.CRITICAL:
            self.audit_logger.critical(log_message)
    
    def _format_log(self, audit_log: AuditLog) -> str:
        """
        格式化审计日志
        
        Args:
            audit_log: 审计日志对象
            
        Returns:
            格式化的日志字符串
        """
        parts = [
            f"action={audit_log.action.value}",
            f"success={audit_log.success}",
        ]
        
        if audit_log.user_id:
            parts.append(f"user_id={audit_log.user_id}")
        if audit_log.username:
            parts.append(f"username={audit_log.username}")
        if audit_log.ip_address:
            parts.append(f"ip={audit_log.ip_address}")
        if audit_log.resource_type:
            parts.append(f"resource_type={audit_log.resource_type}")
        if audit_log.resource_id:
            parts.append(f"resource_id={audit_log.resource_id}")
        if audit_log.error_message:
            parts.append(f"error={audit_log.error_message}")
        if audit_log.details:
            parts.append(f"details={audit_log.details}")
        
        return " | ".join(parts)
    
    def log_video_upload(
        self,
        user_id: str,
        username: str,
        video_id: str,
        ip_address: str,
        filename: str,
        file_size: int,
        success: bool = True,
        error_message: Optional[str] = None
    ) -> None:
        """记录视频上传操作"""
        self.log(
            action=AuditAction.VIDEO_UPLOAD,
            user_id=user_id,
            username=username,
            ip_address=ip_address,
            resource_type="video",
            resource_id=video_id,
            details={
                "filename": filename,
                "file_size": file_size
            },
            success=success,
            error_message=error_message
        )
    
    def log_video_delete(
        self,
        user_id: str,
        username: str,
        video_id: str,
        ip_address: str,
        success: bool = True,
        error_message: Optional[str] = None
    ) -> None:
        """记录视频删除操作"""
        self.log(
            action=AuditAction.VIDEO_DELETE,
            user_id=user_id,
            username=username,
            ip_address=ip_address,
            resource_type="video",
            resource_id=video_id,
            success=success,
            error_message=error_message,
            level=AuditLevel.WARNING
        )
    
    def log_qa_submit(
        self,
        user_id: str,
        username: str,
        video_id: str,
        question: str,
        ip_address: str,
        success: bool = True,
        error_message: Optional[str] = None
    ) -> None:
        """记录问答提交操作"""
        self.log(
            action=AuditAction.QA_SUBMIT,
            user_id=user_id,
            username=username,
            ip_address=ip_address,
            resource_type="video",
            resource_id=video_id,
            details={
                "question": question[:100]  # 只记录前100个字符
            },
            success=success,
            error_message=error_message
        )
    
    def log_login(
        self,
        username: str,
        ip_address: str,
        success: bool = True,
        error_message: Optional[str] = None
    ) -> None:
        """记录登录操作"""
        self.log(
            action=AuditAction.LOGIN,
            username=username,
            ip_address=ip_address,
            success=success,
            error_message=error_message,
            level=AuditLevel.WARNING if not success else AuditLevel.INFO
        )


# 全局审计日志记录器实例
audit_logger = AuditLogger()
