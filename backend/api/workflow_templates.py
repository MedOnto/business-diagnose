"""审批流模板 API - P0-3 多项目支撑（2026-07-25 招待费聚焦）

提供：
- workflow_template CRUD
- workflow_stage CRUD（多级审批阶段）
- 解析 case 的审批流（resolve_flow_for_case）
- 解析 case 的多级审批人（resolve_approvers_for_flow）

端点：
- GET    /api/v1/workflow-templates                 列表模板
- POST   /api/v1/workflow-templates                 新建模板
- GET    /api/v1/workflow-templates/{id}            模板详情（含 stages）
- PATCH  /api/v1/workflow-templates/{id}            更新模板
- DELETE /api/v1/workflow-templates/{id}            级联删除
- GET    /api/v1/workflow-templates/{id}/stages     列出所有阶段
- POST   /api/v1/workflow-templates/{id}/stages     添加阶段
- PATCH  /api/v1/workflow-templates/stages/{sid}    更新阶段
- DELETE /api/v1/workflow-templates/stages/{sid}    删除阶段
- POST   /api/v1/workflow-templates/resolve         解析 case 审批流
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from services.iam import Permission, require_permission
from services import workflow_template_service
from utils.jwt_auth import UserContext, current_user

router = APIRouter()


# ============================================================
# 请求模型
# ============================================================

class TemplateCreate(BaseModel):
    code: str
    name: str
    flow_type: str = Field(..., description="C / A / B")
    project_id: Optional[str] = Field(None, description="NULL=全局默认，非NULL=项目独占")
    subject_role: Optional[str] = None
    approver_role: Optional[str] = None
    cc_roles: Optional[list[str]] = None
    sla_hours: int = 48
    is_default: bool = False
    description: Optional[str] = None


class TemplateUpdate(BaseModel):
    name: Optional[str] = None
    sla_hours: Optional[int] = None
    is_default: Optional[bool] = None
    description: Optional[str] = None
    cc_roles: Optional[list[str]] = None


class StageCreate(BaseModel):
    stage_order: int
    stage_name: str
    approver_role: str
    approver_position_type: Optional[str] = None
    sla_hours: int = 48
    allow_auto_approve: bool = True
    condition_expr: Optional[str] = None


class StageUpdate(BaseModel):
    stage_name: Optional[str] = None
    approver_role: Optional[str] = None
    approver_position_type: Optional[str] = None
    sla_hours: Optional[int] = None
    allow_auto_approve: Optional[bool] = None
    condition_expr: Optional[str] = None


class ResolveRequest(BaseModel):
    case_id: str


# ============================================================
# 模板 CRUD
# ============================================================

@router.get("", summary="列出审批流模板")
async def list_templates(
    project_id: Optional[str] = None,
    flow_type: Optional[str] = None,
    include_global: bool = True,
    user: UserContext = Depends(require_permission(Permission.WORKFLOW_TEMPLATE_READ)),
):
    return workflow_template_service.list_templates(
        project_id=project_id,
        flow_type=flow_type,
        include_global=include_global,
    )


@router.post("", status_code=201, summary="创建审批流模板")
async def create_template(
    req: TemplateCreate,
    user: UserContext = Depends(require_permission(Permission.WORKFLOW_TEMPLATE_CREATE)),
):
    template_id = workflow_template_service.create_template(
        code=req.code,
        name=req.name,
        flow_type=req.flow_type,
        project_id=req.project_id,
        subject_role=req.subject_role,
        approver_role=req.approver_role,
        cc_roles=req.cc_roles,
        sla_hours=req.sla_hours,
        is_default=req.is_default,
        description=req.description,
    )
    return {"id": template_id}


@router.get("/{template_id}", summary="获取审批流模板详情")
async def get_template(
    template_id: str,
    user: UserContext = Depends(require_permission(Permission.WORKFLOW_TEMPLATE_READ)),
):
    tpl = workflow_template_service.get_template(template_id)
    if not tpl:
        raise HTTPException(status_code=404, detail="审批流模板不存在")
    stages = workflow_template_service.list_stages(template_id)
    tpl["stages"] = [
        {
            "id": s.id,
            "stage_order": s.stage_order,
            "stage_name": s.stage_name,
            "approver_role": s.approver_role,
            "approver_position_type": s.approver_position_type,
            "sla_hours": s.sla_hours,
            "allow_auto_approve": s.allow_auto_approve,
            "condition_expr": s.condition_expr,
        }
        for s in stages
    ]
    return tpl


@router.patch("/{template_id}", summary="更新审批流模板")
async def update_template(
    template_id: str,
    req: TemplateUpdate,
    user: UserContext = Depends(require_permission(Permission.WORKFLOW_TEMPLATE_PUBLISH)),
):
    tpl = workflow_template_service.get_template(template_id)
    if not tpl:
        raise HTTPException(status_code=404, detail="审批流模板不存在")
    workflow_template_service.update_template(
        template_id,
        name=req.name,
        sla_hours=req.sla_hours,
        is_default=req.is_default,
        description=req.description,
        cc_roles=req.cc_roles,
    )
    return {"ok": True, "template_id": template_id}


@router.delete("/{template_id}", summary="级联删除审批流模板")
async def delete_template(
    template_id: str,
    user: UserContext = Depends(require_permission(Permission.WORKFLOW_TEMPLATE_DELETE)),
):
    tpl = workflow_template_service.get_template(template_id)
    if not tpl:
        raise HTTPException(status_code=404, detail="审批流模板不存在")
    workflow_template_service.delete_template(template_id)
    return {"ok": True, "deleted_id": template_id}


# ============================================================
# 阶段 CRUD
# ============================================================

@router.get("/{template_id}/stages", summary="列出模板的所有阶段")
async def list_stages(
    template_id: str,
    user: UserContext = Depends(require_permission(Permission.WORKFLOW_TEMPLATE_READ)),
):
    stages = workflow_template_service.list_stages(template_id)
    return [
        {
            "id": s.id,
            "stage_order": s.stage_order,
            "stage_name": s.stage_name,
            "approver_role": s.approver_role,
            "approver_position_type": s.approver_position_type,
            "sla_hours": s.sla_hours,
            "allow_auto_approve": s.allow_auto_approve,
            "condition_expr": s.condition_expr,
        }
        for s in stages
    ]


@router.post("/{template_id}/stages", status_code=201, summary="添加审批阶段")
async def add_stage(
    template_id: str,
    req: StageCreate,
    user: UserContext = Depends(require_permission(Permission.WORKFLOW_TEMPLATE_CREATE)),
):
    tpl = workflow_template_service.get_template(template_id)
    if not tpl:
        raise HTTPException(status_code=404, detail="审批流模板不存在")
    stage_id = workflow_template_service.add_stage(
        template_id=template_id,
        stage_order=req.stage_order,
        stage_name=req.stage_name,
        approver_role=req.approver_role,
        approver_position_type=req.approver_position_type,
        sla_hours=req.sla_hours,
        allow_auto_approve=req.allow_auto_approve,
        condition_expr=req.condition_expr,
    )
    return {"id": stage_id}


@router.patch("/stages/{stage_id}", summary="更新审批阶段")
async def update_stage(
    stage_id: str,
    req: StageUpdate,
    user: UserContext = Depends(require_permission(Permission.WORKFLOW_TEMPLATE_PUBLISH)),
):
    stage = workflow_template_service.get_stage(stage_id)
    if not stage:
        raise HTTPException(status_code=404, detail="审批阶段不存在")
    workflow_template_service.update_stage(
        stage_id,
        stage_name=req.stage_name,
        approver_role=req.approver_role,
        approver_position_type=req.approver_position_type,
        sla_hours=req.sla_hours,
        allow_auto_approve=req.allow_auto_approve,
        condition_expr=req.condition_expr,
    )
    return {"ok": True, "stage_id": stage_id}


@router.delete("/stages/{stage_id}", summary="删除审批阶段")
async def delete_stage(
    stage_id: str,
    user: UserContext = Depends(require_permission(Permission.WORKFLOW_TEMPLATE_DELETE)),
):
    stage = workflow_template_service.get_stage(stage_id)
    if not stage:
        raise HTTPException(status_code=404, detail="审批阶段不存在")
    workflow_template_service.delete_stage(stage_id)
    return {"ok": True, "deleted_id": stage_id}


# ============================================================
# 核心：解析 case 审批流
# ============================================================

@router.post("/resolve", summary="解析 case 的审批流（多级）")
async def resolve_flow(
    req: ResolveRequest,
    user: UserContext = Depends(require_permission(Permission.WORKFLOW_TEMPLATE_READ)),
):
    """根据 case 解析审批流（项目级 → 全局 → 硬编码兜底）"""
    flow = workflow_template_service.resolve_flow_for_case(req.case_id)
    return {
        "template_id": flow.template_id,
        "template_code": flow.template_code,
        "flow_type": flow.flow_type,
        "project_id": flow.project_id,
        "is_project_specific": flow.is_project_specific,
        "source": flow.source,
        "description": flow.description,
        "stages": [
            {
                "stage_order": s.stage_order,
                "stage_name": s.stage_name,
                "approver_role": s.approver_role,
                "approver_position_type": s.approver_position_type,
                "sla_hours": s.sla_hours,
                "allow_auto_approve": s.allow_auto_approve,
                "condition_expr": s.condition_expr,
            }
            for s in flow.stages
        ],
    }


@router.post("/resolve-with-approvers", summary="解析 case 审批流 + 解析每级具体审批人")
async def resolve_with_approvers(
    req: ResolveRequest,
    user: UserContext = Depends(require_permission(Permission.WORKFLOW_TEMPLATE_READ)),
):
    """解析 case 审批流 + 每级具体审批人（person_id）"""
    flow = workflow_template_service.resolve_flow_for_case(req.case_id)
    approvers = workflow_template_service.resolve_approvers_for_flow(req.case_id, flow)
    return {
        "flow": {
            "template_id": flow.template_id,
            "template_code": flow.template_code,
            "flow_type": flow.flow_type,
            "source": flow.source,
            "is_project_specific": flow.is_project_specific,
        },
        "approvers": approvers,
    }
