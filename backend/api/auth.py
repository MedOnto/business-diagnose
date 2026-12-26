"""认证 API - Mock 登录 / JWT 签发 / 当前用户

架构师方案 10.1 权限模型：MVP 阶段使用 JWT 简化实现，生产可替换为 SSO。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from loguru import logger
from pydantic import BaseModel

from models.database import db_conn
from services.iam import Role, get_user_permissions
from utils.jwt_auth import UserContext, create_access_token, current_user

router = APIRouter()


# ============================================================
# 请求/响应模型
# ============================================================

class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict[str, Any]


class UserResponse(BaseModel):
    user_id: str
    name: str
    roles: list[str]
    permissions: list[str]
    org_id: Optional[str] = None
    org_level: Optional[str] = None


# ============================================================
# Mock 账号（MVP 固定 4 个测试账号）
# ============================================================

_MOCK_ACCOUNTS: dict[str, dict[str, Any]] = {
    "admin": {
        "password": "admin123",
        "user_id": "u_admin",
        "name": "系统管理员",
        "roles": [Role.ADMIN],
        "org_id": None,
        "org_level": "NATIONAL",
    },
    "region_mgr": {
        "password": "region123",
        "user_id": "u_region",
        "name": "区域经理",
        "roles": [Role.REGION_MGR],
        "org_id": "org_region_001",
        "org_level": "REGION",
    },
    "district_mgr": {
        "password": "district123",
        "user_id": "u_district",
        "name": "地区经理",
        "roles": [Role.DISTRICT_MGR],
        "org_id": "org_district_001",
        "org_level": "DISTRICT",
    },
    "rep": {
        "password": "rep123",
        "user_id": "u_rep",
        "name": "销售代表",
        "roles": [Role.REP],
        "org_id": "org_district_001",
        "org_level": "DISTRICT",
        "person_id": "p_001",
    },
}


# ============================================================
# 端点
# ============================================================

@router.post("/login", response_model=LoginResponse, summary="Mock 登录")
async def login(req: LoginRequest):
    """Mock 登录（MVP 无 SSO）

    测试账号：
    - admin / admin123（系统管理员）
    - region_mgr / region123（区域经理）
    - district_mgr / district123（地区经理）
    - rep / rep123（销售代表）
    """
    account = _MOCK_ACCOUNTS.get(req.username)
    if not account or account["password"] != req.password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
        )

    roles = account["roles"]
    permissions = get_user_permissions_for_roles(roles)
    user_ctx = UserContext(
        user_id=account["user_id"],
        person_id=account.get("person_id"),
        name=account["name"],
        roles=roles,
        org_id=account.get("org_id"),
        org_level=account.get("org_level"),
        permissions=permissions,
    )
    token = create_access_token(
        user_id=user_ctx.user_id,
        person_id=user_ctx.person_id,
        name=user_ctx.name,
        roles=user_ctx.roles,
        org_id=user_ctx.org_id,
        org_level=user_ctx.org_level,
        permissions=user_ctx.permissions,
    )

    # 记录审计
    try:
        from services.audit_service import log_audit
        log_audit(
            event_type="LOGIN",
            actor=account["user_id"],
            action="login",
            target_type="user",
            target_id=account["user_id"],
        )
    except Exception:
        pass

    return LoginResponse(
        access_token=token,
        user=user_ctx.to_dict(),
    )


@router.get("/me", response_model=UserResponse, summary="获取当前用户")
async def get_current_user(user: UserContext = Depends(current_user)):
    """获取当前登录用户信息"""
    return UserResponse(
        user_id=user.user_id,
        name=user.name,
        roles=user.roles,
        permissions=user.permissions,
        org_id=user.org_id,
        org_level=user.org_level,
    )


@router.post("/refresh", response_model=LoginResponse, summary="刷新 Token")
async def refresh_token(user: UserContext = Depends(current_user)):
    """刷新 JWT Token"""
    new_token = create_access_token(
        user_id=user.user_id,
        person_id=user.person_id,
        name=user.name,
        roles=user.roles,
        org_id=user.org_id,
        org_level=user.org_level,
        permissions=user.permissions,
    )
    return LoginResponse(
        access_token=new_token,
        user=user.to_dict(),
    )


# ============================================================
# 辅助函数
# ============================================================

def get_user_permissions_for_roles(roles: list[str]) -> list[str]:
    """根据角色获取权限列表"""
    from services.iam import ROLE_PERMISSIONS
    perms = set()
    for role in roles:
        role_perms = ROLE_PERMISSIONS.get(role, [])
        if "*" in role_perms:
            return ["*"]
        perms.update(role_perms)
    return list(perms)


__all__ = ["router"]
