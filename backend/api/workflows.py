"""工作流 API - 工作流实例 + 审批 + 升级

架构师方案 11.3：工作流实例 / 升级 / 申诉裁决 / 改进计划审批 / 检查点更新
- GET  /workflows/{workflow_id} 查询工作流实例（含 tasks）
- POST /workflows/{workflow_id}:escalate 升级
- POST /appeals/{appeal_id}:decide 申诉裁决
- POST /plans/{plan_id}:approve 审批通过
- POST /plans/{plan_id}:reject 打回重写
- POST /plans/{plan_id}/checkpoints 更新执行进展
- PATCH /plans/{plan_id}/stage-checkpoint 阶段验收（P2 §4.7）
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from loguru import logger

from models.database import db_conn
from models.schemas import (
    AppealDecideRequest,
    CheckpointUpdateRequest,
    EscalateRequest,
    PlanApproveRequest,
    PlanCheckpointRequest,
    PlanRejectRequest,
)
from services.audit_service import AuditEventType, log_audit
from services.event_bus import publish_event
from services.iam import Permission
from services.workflow_engine import (
    approve,
    escalate,
    get_workflow,
    get_workflow_by_case,
    reject,
    transition,
)
from utils.jwt_auth import UserContext, current_user, require_permission

router = APIRouter()


# ============================================================
# 端点
# ============================================================

@router.get("/workflows/{workflow_id}", summary="查询工作流实例")
async def get_workflow_instance(
    workflow_id: str,
    user: UserContext = Depends(current_user),
):
    """查询工作流实例（含关联 tasks）+ 模板来源（多项目支撑 2026-07-25）"""
    wf = get_workflow(workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail="工作流实例不存在")

    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM task WHERE workflow_id = ?",
            (workflow_id,),
        )
        tasks = [dict(r) for r in cur.fetchall()]

    # 多项目支撑 P0-3：实时解析模板来源（项目级/全局/硬编码兜底）
    template_source = "hardcoded_fallback"
    template_id = None
    template_code = None
    case_id = wf.get("case_id")
    if case_id:
        try:
            from services.workflow_template_service import resolve_flow_for_case
            resolved = resolve_flow_for_case(case_id)
            template_source = resolved.source
            template_id = resolved.template_id
            template_code = resolved.template_code
        except Exception as e:
            logger.debug(f"解析模板来源失败（fallback hardcoded）: {e}")

    return {
        **wf,
        "tasks": tasks,
        "template_source": template_source,
        "template_id": template_id,
        "template_code": template_code,
    }


@router.post("/workflows/{workflow_id}:escalate", summary="升级工作流")
async def escalate_workflow(
    workflow_id: str,
    req: EscalateRequest,
    user: UserContext = Depends(require_permission(Permission.WORKFLOW_ESCALATE)),
):
    """升级工作流（黑灯 48h / 红灯 7 天）"""
    result = escalate(workflow_id, req.reason_code, req.target_role)

    # 发布事件
    try:
        publish_event(
            "EscalationTriggered",
            producer="workflows_api",
            subject_ref=workflow_id,
            summary={
                "workflow_id": workflow_id,
                "reason_code": req.reason_code,
                "target_role": req.target_role,
            },
        )
    except Exception as e:
        logger.warning(f"发布 EscalationTriggered 事件失败: {e}")

    # 写审计
    try:
        log_audit(
            event_type=AuditEventType.CASE_ESCALATED,
            actor=user.user_id,
            action="escalate",
            target_type="workflow_instance",
            target_id=workflow_id,
            reason=req.reason_code,
        )
    except Exception as e:
        logger.warning(f"写审计失败: {e}")

    return result


@router.post("/appeals/{appeal_id}:decide", summary="申诉裁决")
async def decide_appeal(
    appeal_id: str,
    req: AppealDecideRequest,
    user: UserContext = Depends(require_permission(Permission.CASE_DECIDE_APPEAL)),
):
    """申诉裁决：UPHELD 保持原判（→ APPROVAL_PENDING）；OVERTURNED 重判（→ DIAGNOSED）"""
    now = datetime.now().isoformat()

    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM appeal WHERE id = ?", (appeal_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="申诉不存在")
        appeal = dict(row)

        # 更新 appeal
        conn.execute(
            """
            UPDATE appeal
            SET decision = ?, decided_by = ?, decided_at = ?, comment = ?, status = ?
            WHERE id = ?
            """,
            (req.decision, user.user_id, now, req.comment, req.decision, appeal_id),
        )

    # 工作流状态推进（best-effort）
    target_state = "APPROVAL_PENDING" if req.decision == "UPHELD" else "DIAGNOSED"
    try:
        wf = get_workflow_by_case(appeal["case_id"])
        if wf:
            transition(wf["id"], target_state, actor=user.user_id, note=f"appeal {req.decision}")
    except Exception as e:
        logger.warning(f"工作流状态推进失败: {e}")

    # 发布事件
    try:
        publish_event(
            "AppealDecided",
            producer="workflows_api",
            subject_ref=appeal["case_id"],
            summary={"appeal_id": appeal_id, "decision": req.decision},
        )
    except Exception as e:
        logger.warning(f"发布 AppealDecided 事件失败: {e}")

    # 写审计
    try:
        log_audit(
            event_type=AuditEventType.APPEAL_DECIDED,
            actor=user.user_id,
            action="decide_appeal",
            target_type="appeal",
            target_id=appeal_id,
            metadata={"decision": req.decision},
        )
    except Exception as e:
        logger.warning(f"写审计失败: {e}")

    return {"appeal_id": appeal_id, "decision": req.decision, "status": req.decision}


@router.post("/plans/{plan_id}:approve", summary="审批通过改进计划")
async def approve_plan(
    plan_id: str,
    req: PlanApproveRequest,
    user: UserContext = Depends(require_permission(Permission.PLAN_APPROVE)),
):
    """审批通过：推进工作流到 IN_PROGRESS，更新 plan 状态"""
    now = datetime.now().isoformat()

    with db_conn() as conn:
        # 查 plan
        cur = conn.execute("SELECT * FROM improvement_plan WHERE id = ?", (plan_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="改进计划不存在")
        plan = dict(row)

    # 调用 workflow_engine.approve
    wf = get_workflow_by_case(plan["case_id"])
    if not wf:
        raise HTTPException(status_code=404, detail="未找到关联的工作流实例")
    result = approve(wf["id"], approver=user.user_id, comment=req.comment)

    # 更新 plan
    with db_conn() as conn:
        conn.execute(
            """
            UPDATE improvement_plan
            SET approval_status = ?, approved_by = ?, approved_at = ?, status = ?
            WHERE id = ?
            """,
            ("APPROVED", user.user_id, now, "APPROVED", plan_id),
        )

    # 发布事件
    try:
        publish_event(
            "ImprovementPlanApproved",
            producer="workflows_api",
            subject_ref=plan_id,
            summary={"plan_id": plan_id},
        )
    except Exception as e:
        logger.warning(f"发布 ImprovementPlanApproved 事件失败: {e}")

    # 写审计
    try:
        log_audit(
            event_type=AuditEventType.PLAN_APPROVED,
            actor=user.user_id,
            action="approve_plan",
            target_type="improvement_plan",
            target_id=plan_id,
        )
    except Exception as e:
        logger.warning(f"写审计失败: {e}")

    return {"plan_id": plan_id, "status": "APPROVED"}


@router.post("/plans/{plan_id}:reject", summary="打回重写改进计划")
async def reject_plan(
    plan_id: str,
    req: PlanRejectRequest,
    user: UserContext = Depends(require_permission(Permission.PLAN_REJECT)),
):
    """打回重写：工作流回到 PLAN_PENDING，更新 plan 状态"""
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM improvement_plan WHERE id = ?", (plan_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="改进计划不存在")
        plan = dict(row)

    # 调用 workflow_engine.reject
    wf = get_workflow_by_case(plan["case_id"])
    if not wf:
        raise HTTPException(status_code=404, detail="未找到关联的工作流实例")
    result = reject(wf["id"], approver=user.user_id, reason=req.reason)

    # 更新 plan
    with db_conn() as conn:
        conn.execute(
            """
            UPDATE improvement_plan
            SET approval_status = ?, status = ?
            WHERE id = ?
            """,
            ("REJECTED", "REJECTED", plan_id),
        )

    # 发布事件
    try:
        publish_event(
            "ImprovementPlanRejected",
            producer="workflows_api",
            subject_ref=plan_id,
            summary={"plan_id": plan_id, "reason": req.reason},
        )
    except Exception as e:
        logger.warning(f"发布 ImprovementPlanRejected 事件失败: {e}")

    # 写审计
    try:
        log_audit(
            event_type=AuditEventType.PLAN_REJECTED,
            actor=user.user_id,
            action="reject_plan",
            target_type="improvement_plan",
            target_id=plan_id,
            reason=req.reason,
        )
    except Exception as e:
        logger.warning(f"写审计失败: {e}")

    return {"plan_id": plan_id, "status": "REJECTED", "reason": req.reason}


@router.post("/plans/{plan_id}/checkpoints", summary="更新执行进展")
async def update_checkpoint(
    plan_id: str,
    req: CheckpointUpdateRequest,
    user: UserContext = Depends(require_permission(Permission.PLAN_CHECKPOINT)),
):
    """更新 plan_action 的 actual/checkpoint_at/note"""
    now = datetime.now().isoformat()

    with db_conn() as conn:
        # 校验 action 存在且属于该 plan
        cur = conn.execute(
            "SELECT * FROM plan_action WHERE id = ? AND plan_id = ?",
            (req.action_id, plan_id),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="计划动作不存在")

        conn.execute(
            """
            UPDATE plan_action
            SET actual = ?, checkpoint_at = ?, note = ?
            WHERE id = ?
            """,
            (req.actual, now, req.note, req.action_id),
        )

    # 发布事件
    try:
        publish_event(
            "CheckpointUpdated",
            producer="workflows_api",
            subject_ref=plan_id,
            summary={"action_id": req.action_id, "actual": req.actual},
        )
    except Exception as e:
        logger.warning(f"发布 CheckpointUpdated 事件失败: {e}")

    return {"action_id": req.action_id, "updated": True, "actual": req.actual}


@router.patch("/plans/{plan_id}/stage-checkpoint", summary="阶段验收（P2 §4.7 PDCA 闭环）")
async def update_stage_checkpoint(
    plan_id: str,
    req: PlanCheckpointRequest,
    user: UserContext = Depends(require_permission(Permission.PLAN_CHECKPOINT)),
):
    """P2 提案 §4.7：阶段验收（PDCA 阶段检查点）

    - 写入 improvement_plan.checkpoint_at / attainment_rate / signal_cleared
    - 写审计事件
    - 发布 PlanStageCheckpointed 事件
    """
    now = datetime.now().isoformat()
    checkpoint_at = req.checkpoint_at or now

    # 合法性校验
    if req.attainment_rate is not None and not (0.0 <= req.attainment_rate <= 1.0):
        raise HTTPException(status_code=422, detail="attainment_rate 必须在 0-1 之间")

    with db_conn() as conn:
        cur = conn.execute("SELECT id, status FROM improvement_plan WHERE id = ?", (plan_id,))
        plan = cur.fetchone()
        if not plan:
            raise HTTPException(status_code=404, detail="改进计划不存在")

        conn.execute(
            """
            UPDATE improvement_plan
            SET checkpoint_at = COALESCE(?, checkpoint_at),
                attainment_rate = COALESCE(?, attainment_rate),
                signal_cleared = COALESCE(?, signal_cleared)
            WHERE id = ?
            """,
            (checkpoint_at, req.attainment_rate,
             1 if req.signal_cleared else 0 if req.signal_cleared is not None else None,
             plan_id),
        )

    # 审计
    try:
        log_audit(
            event_type=AuditEventType.PLAN_CHECKPOINT_UPDATED,
            actor=user.user_id,
            action="stage_checkpoint",
            target_type="improvement_plan",
            target_id=plan_id,
            metadata={
                "checkpoint_at": checkpoint_at,
                "attainment_rate": req.attainment_rate,
                "signal_cleared": req.signal_cleared,
                "note": req.note,
            },
        )
    except Exception as e:
        logger.warning(f"写阶段验收审计失败: {e}")

    # 事件
    try:
        publish_event(
            "PlanStageCheckpointed",
            producer="workflows_api",
            subject_ref=plan_id,
            summary={
                "plan_id": plan_id,
                "checkpoint_at": checkpoint_at,
                "attainment_rate": req.attainment_rate,
                "signal_cleared": req.signal_cleared,
            },
        )
    except Exception as e:
        logger.warning(f"发布 PlanStageCheckpointed 事件失败: {e}")

    return {
        "plan_id": plan_id,
        "checkpoint_at": checkpoint_at,
        "attainment_rate": req.attainment_rate,
        "signal_cleared": req.signal_cleared,
        "updated": True,
    }


@router.post("/workflows/{workflow_id}:archive", summary="归档工作流")
async def archive_workflow(
    workflow_id: str,
    user: UserContext = Depends(current_user),
):
    """归档工作流：将 CLOSED/PARTIAL/UNRESOLVED 的工作流标记为归档

    归档后工作流不再接受状态转换，但可查询历史记录。
    """
    wf = get_workflow(workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail="工作流实例不存在")

    terminal_states = {"CLOSED", "PARTIAL", "UNRESOLVED"}
    if wf["state"] not in terminal_states:
        raise HTTPException(
            status_code=422,
            detail=f"仅终态工作流可归档，当前状态: {wf['state']}，需为 {terminal_states} 之一",
        )

    now = datetime.now().isoformat()
    with db_conn() as conn:
        conn.execute(
            """
            UPDATE workflow_instance
            SET state = 'CLOSED', updated_at = ?,
                sla_deadline = NULL
            WHERE id = ? AND state IN ('CLOSED', 'PARTIAL', 'UNRESOLVED')
            """,
            (now, workflow_id),
        )

    # 写审计
    try:
        from services.audit_service import AuditEventType, log_audit
        log_audit(
            event_type=AuditEventType.CASE_CLOSED,
            actor=user.user_id,
            action="archive",
            target_type="workflow_instance",
            target_id=workflow_id,
            reason="归档",
        )
    except Exception as e:
        logger.warning(f"写审计失败: {e}")

    return {
        "workflow_id": workflow_id,
        "previous_state": wf["state"],
        "current_state": "CLOSED",
        "archived": True,
        "archived_at": now,
    }


__all__ = ["router"]
