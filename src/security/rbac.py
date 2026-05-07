"""
基于角色的访问控制 (RBAC) - Task 13.1
实现角色和权限管理 (需求 15.4)
"""

import logging
from enum import Enum
from typing import List

from fastapi import HTTPException, status

from .auth import User

logger = logging.getLogger(__name__)


class Permission(str, Enum):
    """权限枚举"""
    # 视频权限
    VIDEO_UPLOAD = "video:upload"
    VIDEO_VIEW = "video:view"
    VIDEO_DELETE = "video:delete"
    VIDEO_MANAGE = "video:manage"
    
    # 问答权限
    QA_SUBMIT = "qa:submit"
    QA_VIEW = "qa:view"
    
    # 系统权限
    SYSTEM_ADMIN = "system:admin"
    SYSTEM_MONITOR = "system:monitor"
    
    # 用户管理权限
    USER_MANAGE = "user:manage"
    USER_VIEW = "user:view"


class Role(str, Enum):
    """角色枚举"""
    ADMIN = "admin"
    USER = "user"
    VIEWER = "viewer"
    GUEST = "guest"


# 角色权限映射
ROLE_PERMISSIONS = {
    Role.ADMIN: [
        Permission.VIDEO_UPLOAD,
        Permission.VIDEO_VIEW,
        Permission.VIDEO_DELETE,
        Permission.VIDEO_MANAGE,
        Permission.QA_SUBMIT,
        Permission.QA_VIEW,
        Permission.SYSTEM_ADMIN,
        Permission.SYSTEM_MONITOR,
        Permission.USER_MANAGE,
        Permission.USER_VIEW,
    ],
    Role.USER: [
        Permission.VIDEO_UPLOAD,
        Permission.VIDEO_VIEW,
        Permission.VIDEO_DELETE,
        Permission.QA_SUBMIT,
        Permission.QA_VIEW,
    ],
    Role.VIEWER: [
        Permission.VIDEO_VIEW,
        Permission.QA_VIEW,
    ],
    Role.GUEST: [
        Permission.VIDEO_VIEW,
    ],
}


def get_role_permissions(role: str) -> List[Permission]:
    """
    获取角色的所有权限
    
    Args:
        role: 角色名称
        
    Returns:
        权限列表
    """
    try:
        role_enum = Role(role)
        return ROLE_PERMISSIONS.get(role_enum, [])
    except ValueError:
        logger.warning(f"Unknown role: {role}")
        return []


def has_permission(user: User, permission: Permission) -> bool:
    """
    检查用户是否有指定权限
    
    Args:
        user: 用户对象
        permission: 权限
        
    Returns:
        是否有权限
    """
    user_permissions = get_role_permissions(user.role)
    return permission in user_permissions


def check_permission(user: User, permission: Permission) -> None:
    """
    检查用户权限，无权限则抛出异常
    
    Args:
        user: 用户对象
        permission: 所需权限
        
    Raises:
        HTTPException: 无权限时抛出403错误
    """
    if not has_permission(user, permission):
        logger.warning(
            f"Permission denied: user={user.username}, "
            f"role={user.role}, permission={permission}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"权限不足：需要 {permission.value} 权限"
        )
    
    logger.debug(f"Permission granted: user={user.username}, permission={permission}")


def require_permission(permission: Permission):
    """
    权限检查装饰器工厂
    
    Args:
        permission: 所需权限
        
    Returns:
        装饰器函数
    """
    def decorator(func):
        async def wrapper(user: User, *args, **kwargs):
            check_permission(user, permission)
            return await func(user, *args, **kwargs)
        return wrapper
    return decorator
