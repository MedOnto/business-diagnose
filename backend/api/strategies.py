"""策略 API - P0-1 多项目支撑（2026-07-25 招待费聚焦）

提供：
- 策略主数据 CRUD
- 策略版本 CRUD + 审批发布
- 策略动作 CRUD
- 规则-策略联动 recommend

端点：
- GET    /api/v1/strategies            列表
- POST   /api/v1/strategies            新建
- GET    /api/v1/strategies/{id}       详情
- PATCH  /api/v1/strategies/{id}       更新状态
- DELETE /api/v1/strategies/{id}       级联删除
- GET    /api/v1/strategies/{id}/versions    列出所有版本
- POST   /api/v1/strategies/{id}/versions    新建版本
- POST   /api/v1/strategies/versions/{vid}/publish    发布版本
- POST   /api/v1/strategies/versions/{vid}/retire     下线版本
- GET    /api/v1/strategies/versions/{vid}/actions    列出动作
- POST   /api/v1/strategies/versions/{vid}/actions    新增动作
- DELETE /api/v1/strategies/actions/{aid}             删除动作
- POST   /api/v1/strategies/recommend                  根据规则结果推荐
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from services.iam import Permission, require_permission
from services import strategy_engine
from utils.jwt_auth import UserContext, current_user

router = APIRouter()


# ============================================================
# 请求模型
# ============================================================

class StrategyCreate(BaseModel):
    project_version_id: str
    code: str
    name: str
    scope: Optional[dict[str, Any]] = None
    description: Optional[str] = None


class StrategyUpdate(BaseModel):
    status: Optional[str] = None


class StrategyVersionCreate(BaseModel):
    version: str
    spec: dict[str, Any]
    change_note: Optional[str] = None
    effective_from: Optional[str] = None


class ActionCreate(BaseModel):
    action_type: str = Field(..., description="EMAIL/SMS/HOOK/UPDATE_FIELD/CREATE_TASK")
    target: Optional[str] = None
    params: Optional[dict[str, Any]] = None
    sort_order: int = 0
    enabled: bool = True


class RecommendRequest(BaseModel):
    project_version_id: str
    rule_result: dict[str, Any]
    subject_id: Optional[str] = None


# ============================================================
# 主数据 CRUD
# ============================================================

@router.get("", summary="列出策略")
async def list_strategies(
    project_version_id: Optional[str] = None,
    status: Optional[str] = None,
    user: UserContext = Depends(require_permission(Permission.STRATEGY_READ)),
):
    """列出策略（按 project_version_id + status 过滤）"""
    return strategy_engine.list_strategies(
        project_version_id=project_version_id,
        status=status,
    )


@router.post("", status_code=201, summary="创建策略")
async def create_strategy(
    req: StrategyCreate,
    user: UserContext = Depends(require_permission(Permission.STRATEGY_CREATE)),
):
    """创建策略主数据（DRAFT 状态）"""
    strategy_id = strategy_engine.create_strategy(
        project_version_id=req.project_version_id,
        code=req.code,
        name=req.name,
        scope=req.scope,
        description=req.description,
    )
    return {"id": strategy_id}


@router.get("/{strategy_id}", summary="获取策略详情")
async def get_strategy(
    strategy_id: str,
    user: UserContext = Depends(require_permission(Permission.STRATEGY_READ)),
):
    """获取策略详情（含 scope 解析）"""
    s = strategy_engine.get_strategy(strategy_id)
    if not s:
        raise HTTPException(status_code=404, detail="策略不存在")
    return s


@router.patch("/{strategy_id}", summary="更新策略状态")
async def update_strategy(
    strategy_id: str,
    req: StrategyUpdate,
    user: UserContext = Depends(require_permission(Permission.STRATEGY_PUBLISH)),
):
    """更新策略状态（DRAFT / ACTIVE / RETIRED）"""
    s = strategy_engine.get_strategy(strategy_id)
    if not s:
        raise HTTPException(status_code=404, detail="策略不存在")
    if req.status:
        strategy_engine.update_strategy_status(strategy_id, req.status, actor=user.name)
    return {"ok": True, "strategy_id": strategy_id}


@router.delete("/{strategy_id}", summary="级联删除策略")
async def delete_strategy(
    strategy_id: str,
    user: UserContext = Depends(require_permission(Permission.STRATEGY_DELETE)),
):
    """级联删除策略主数据及其版本/动作"""
    s = strategy_engine.get_strategy(strategy_id)
    if not s:
        raise HTTPException(status_code=404, detail="策略不存在")
    strategy_engine.delete_strategy(strategy_id)
    return {"ok": True, "deleted_id": strategy_id}


# ============================================================
# 版本
# ============================================================

@router.get("/{strategy_id}/versions", summary="列出策略的所有版本")
async def list_versions(
    strategy_id: str,
    user: UserContext = Depends(require_permission(Permission.STRATEGY_READ)),
):
    return strategy_engine.list_versions(strategy_id)


@router.post("/{strategy_id}/versions", status_code=201, summary="新建策略版本")
async def create_version(
    strategy_id: str,
    req: StrategyVersionCreate,
    user: UserContext = Depends(require_permission(Permission.STRATEGY_CREATE)),
):
    s = strategy_engine.get_strategy(strategy_id)
    if not s:
        raise HTTPException(status_code=404, detail="策略不存在")
    version_id = strategy_engine.create_strategy_version(
        strategy_id=strategy_id,
        version=req.version,
        spec=req.spec,
        change_note=req.change_note,
        effective_from=req.effective_from,
    )
    return {"id": version_id}


@router.get("/versions/{version_id}", summary="获取策略版本详情")
async def get_version(
    version_id: str,
    user: UserContext = Depends(require_permission(Permission.STRATEGY_READ)),
):
    v = strategy_engine.get_version(version_id)
    if not v:
        raise HTTPException(status_code=404, detail="策略版本不存在")
    return v


@router.post("/versions/{version_id}/publish", summary="发布策略版本")
async def publish_version(
    version_id: str,
    user: UserContext = Depends(require_permission(Permission.STRATEGY_PUBLISH)),
):
    """发布版本：DRAFT → ACTIVE"""
    v = strategy_engine.get_version(version_id)
    if not v:
        raise HTTPException(status_code=404, detail="策略版本不存在")
    strategy_engine.publish_version(version_id, approver=user.name)
    return {"ok": True, "version_id": version_id}


@router.post("/versions/{version_id}/retire", summary="下线策略版本")
async def retire_version(
    version_id: str,
    user: UserContext = Depends(require_permission(Permission.STRATEGY_PUBLISH)),
):
    """下线版本：ACTIVE → RETIRED"""
    v = strategy_engine.get_version(version_id)
    if not v:
        raise HTTPException(status_code=404, detail="策略版本不存在")
    strategy_engine.retire_version(version_id, actor=user.name)
    return {"ok": True, "version_id": version_id}


# ============================================================
# 动作
# ============================================================

@router.get("/versions/{version_id}/actions", summary="列出策略动作")
async def list_actions(
    version_id: str,
    user: UserContext = Depends(require_permission(Permission.STRATEGY_READ)),
):
    return strategy_engine.list_actions(version_id)


@router.post("/versions/{version_id}/actions", status_code=201, summary="添加策略动作")
async def add_action(
    version_id: str,
    req: ActionCreate,
    user: UserContext = Depends(require_permission(Permission.STRATEGY_CREATE)),
):
    action_id = strategy_engine.add_action(
        strategy_version_id=version_id,
        action_type=req.action_type,
        target=req.target,
        params=req.params,
        sort_order=req.sort_order,
        enabled=req.enabled,
    )
    return {"id": action_id}


@router.delete("/actions/{action_id}", summary="删除策略动作")
async def remove_action(
    action_id: str,
    user: UserContext = Depends(require_permission(Permission.STRATEGY_DELETE)),
):
    strategy_engine.delete_action(action_id)
    return {"ok": True, "deleted_id": action_id}


# ============================================================
# 规则-策略联动（核心 P0-1）
# ============================================================

@router.post("/recommend", summary="根据规则结果推荐策略")
async def recommend(
    req: RecommendRequest,
    user: UserContext = Depends(require_permission(Permission.STRATEGY_READ)),
):
    """根据规则命中结果（color/classification/responseLevel/domain）推荐匹配策略"""
    return strategy_engine.recommend_strategies(
        project_version_id=req.project_version_id,
        rule_result=req.rule_result,
        subject_id=req.subject_id,
    )
