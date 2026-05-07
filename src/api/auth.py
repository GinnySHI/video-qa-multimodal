"""
用户认证 API（Feature 9: 用户登录系统）
- POST /api/auth/register  注册
- POST /api/auth/login     登录（返回 JWT）
- GET  /api/auth/me        当前用户信息
- POST /api/auth/logout    登出（前端清除 token）
"""

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.database.connection import get_db
from src.database.crud import UserAccountCRUD

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])

# ─── JWT helpers ─────────────────────────────────────────────────────────────

SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-prod")
ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 24 * 7  # 7 天

bearer_scheme = HTTPBearer(auto_error=False)


def _hash_password(password: str) -> str:
    import hashlib, secrets
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260000)
    return f"{salt}:{h.hex()}"


def _verify_password(password: str, hashed: str) -> bool:
    import hashlib
    try:
        salt, stored_hash = hashed.split(":", 1)
        h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260000)
        return h.hex() == stored_hash
    except Exception:
        return False


def _create_token(user_id: str, username: str, role: str) -> str:
    try:
        import jwt
    except ImportError:
        import jose.jwt as jwt  # type: ignore
    payload = {
        "sub": user_id,
        "username": username,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_EXPIRE_HOURS),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def _decode_token(token: str) -> Optional[dict]:
    try:
        try:
            import jwt
            return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        except ImportError:
            import jose.jwt as _jwt  # type: ignore
            return _jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        return None


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[dict]:
    """依赖注入：从 Bearer token 解析当前用户（可选认证）。"""
    if not credentials:
        return None
    payload = _decode_token(credentials.credentials)
    if not payload:
        return None
    user = UserAccountCRUD.get_by_id(db, payload.get("sub", ""))
    if not user or not user.is_active:
        return None
    return {"id": user.id, "username": user.username, "role": user.role}


def require_user(current_user: Optional[dict] = Depends(get_current_user)):
    """依赖注入：要求已登录。"""
    if not current_user:
        raise HTTPException(status_code=401, detail={"error": "UNAUTHORIZED"})
    return current_user


def require_admin(current_user: dict = Depends(require_user)):
    """依赖注入：要求管理员权限。"""
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail={"error": "FORBIDDEN"})
    return current_user


# ─── 请求/响应模型 ─────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6, max_length=100)
    email: Optional[str] = Field(default=None, max_length=200)


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    username: str
    role: str
    expires_in: int = TOKEN_EXPIRE_HOURS * 3600


# ─── 路由 ─────────────────────────────────────────────────────────────────────

@router.post("/register", status_code=status.HTTP_201_CREATED, summary="用户注册")
async def register(request: RegisterRequest, db: Session = Depends(get_db)):
    if UserAccountCRUD.get_by_username(db, request.username):
        raise HTTPException(status_code=409, detail={"error": "USERNAME_EXISTS",
                                                      "message": "用户名已被占用"})
    hashed = _hash_password(request.password)
    # 第一个用户自动成为管理员
    from src.database.models import UserAccount
    is_first = db.query(UserAccount).count() == 0
    role = "admin" if is_first else "user"
    user = UserAccountCRUD.create(db, request.username, hashed, request.email, role)
    logger.info(f"New user registered: {user.username} (role={role})")
    return {"user_id": user.id, "username": user.username, "role": user.role}


@router.post("/login", response_model=TokenResponse, summary="用户登录")
async def login(request: LoginRequest, db: Session = Depends(get_db)):
    user = UserAccountCRUD.get_by_username(db, request.username)
    if not user or not _verify_password(request.password, user.hashed_password):
        raise HTTPException(status_code=401, detail={"error": "INVALID_CREDENTIALS",
                                                      "message": "用户名或密码错误"})
    if not user.is_active:
        raise HTTPException(status_code=403, detail={"error": "ACCOUNT_DISABLED"})
    UserAccountCRUD.update_last_login(db, user.id)
    token = _create_token(user.id, user.username, user.role)
    logger.info(f"User logged in: {user.username}")
    return TokenResponse(access_token=token, user_id=user.id,
                         username=user.username, role=user.role)


@router.get("/me", summary="获取当前用户信息")
async def get_me(current_user: dict = Depends(require_user)):
    return current_user


@router.post("/logout", summary="登出")
async def logout():
    return {"message": "已登出，请在客户端清除 token"}
