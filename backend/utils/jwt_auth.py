"""JWT 认证 - FastAPI 依赖注入

架构师方案 10.1 权限模型：SSO + RBAC + ABAC + 行列权限
MVP 阶段使用 JWT 简化实现，生产可替换为 SSO。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from loguru import logger

from utils.config import settings


# ============================================================
# 用户上下文
# ============================================================

@dataclass
class UserContext:
    """请求用户上下文（从 JWT 解码）"""
    user_id: str
    person_id: Optional[str] = None
    name: str = ""
    roles: list[str] = None  # type: ignore[assignment]
    org_id: Optional[str] = None
    org_level: Optional[str] = None
    permissions: list[str] = None  # type: ignore[assignment]

    def __post_init__(self):
        if self.roles is None:
            self.roles = []
        if self.permissions is None:
            self.permissions = []

    def has_role(self, role: str) -> bool:
        return role in self.roles

    def has_permission(self, perm: str) -> bool:
        if "admin" in self.roles or "*" in self.permissions:
            return True
        return perm in self.permissions

    def get(self, key: str, default: Any = None) -> Any:
        """兼容 dict.get() 调用（供 api/advisor.py 等使用）"""
        return getattr(self, key, default)

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "person_id": self.person_id,
            "name": self.name,
            "roles": self.roles,
            "org_id": self.org_id,
            "org_level": self.org_level,
            "permissions": self.permissions,
        }


# ============================================================
# JWT 编解码
# ============================================================

_bearer = HTTPBearer(auto_error=False)


def create_access_token(
    user_id: str,
    person_id: Optional[str] = None,
    name: str = "",
    roles: Optional[list[str]] = None,
    org_id: Optional[str] = None,
    org_level: Optional[str] = None,
    permissions: Optional[list[str]] = None,
    expires_hours: Optional[int] = None,
) -> str:
    """签发 JWT"""
    now = datetime.now(timezone.utc)
    exp = now + timedelta(hours=expires_hours or settings.JWT_EXPIRE_HOURS)
    payload = {
        "sub": user_id,
        "person_id": person_id,
        "name": name,
        "roles": roles or [],
        "org_id": org_id,
        "org_level": org_level,
        "permissions": permissions or [],
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> UserContext:
    """解码 JWT → UserContext"""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        return UserContext(
            user_id=payload.get("sub", ""),
            person_id=payload.get("person_id"),
            name=payload.get("name", ""),
            roles=payload.get("roles", []),
            org_id=payload.get("org_id"),
            org_level=payload.get("org_level"),
            permissions=payload.get("permissions", []),
        )
    except JWTError as e:
        logger.warning(f"JWT 解码失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"token 无效: {e}",
            headers={"WWW-Authenticate": "Bearer"},
        )


# ============================================================
# FastAPI 依赖
# ============================================================

async def current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> UserContext:
    """FastAPI 依赖：当前用户"""
    if creds is None or not creds.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未提供认证凭据",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return decode_token(creds.credentials)


async def current_user_optional(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> Optional[UserContext]:
    """FastAPI 依赖：可选用户（匿名也允许）"""
    if creds is None or not creds.credentials:
        return None
    try:
        return decode_token(creds.credentials)
    except HTTPException:
        return None


def require_role(*roles: str):
    """FastAPI 依赖工厂：要求任一角色"""
    async def _checker(user: UserContext = Depends(current_user)) -> UserContext:
        if not any(user.has_role(r) for r in roles) and "admin" not in user.roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"需要角色之一: {roles}",
            )
        return user
    return _checker


def require_permission(*perms):
    """FastAPI 依赖工厂：要求任一权限

    权限既可传 `Permission` 枚举成员（其值为字符串），也可传裸字符串，
    统一 coerce 为 str 后与用户权限比对（单源真相 = iam.Permission 枚举）。
    """
    normalized = [str(p) for p in perms]
    async def _checker(user: UserContext = Depends(current_user)) -> UserContext:
        if not any(user.has_permission(p) for p in normalized):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"需要权限之一: {normalized}",
            )
        return user
    return _checker


def get_trace_id(request: Request) -> str:
    """从请求头获取或生成 trace_id"""
    trace_id = request.headers.get("X-Trace-Id")
    if not trace_id:
        import uuid
        trace_id = f"tr_{uuid.uuid4().hex[:16]}"
    return trace_id
