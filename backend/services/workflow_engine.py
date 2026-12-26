"""工作流引擎 - 状态机 + 三审批流 + SLA

架构师方案 8 工作流与月度闭环：
- 8.1 月度时间轴：M.1-3 拉数 / M.4-10 扫描 / M.11 抽检 / M.12 推送 / M.12-19 反馈 / M.19-21 审批 / M+1.12 复核
- 8.2 三审批流：C 代表层 / A 地区层 / B 区域层
- 8.3 状态机：DRAFT → DATA_READY → ... → CLOSED
- 8.4 闭环判定：闭环 / 部分闭环 / 未闭环

SLA：
- 黑灯 48h 自动升级
- 红灯 7 天
- 审批 2 工作日默认同意（高风险事项除外）
"""
from __future__ import annotations

from contextlib import nullcontext

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Optional

from loguru import logger

from models.database import db_conn
from models.schemas import WorkflowState


# ============================================================
# 状态机定义
# ============================================================

# 合法状态转换（架构师 8.3）
STATE_TRANSITIONS: dict[str, list[str]] = {
    WorkflowState.DRAFT:             [WorkflowState.DATA_READY, WorkflowState.DATA_BLOCKED, WorkflowState.CANCELLED],
    WorkflowState.DATA_BLOCKED:      [WorkflowState.DATA_READY, WorkflowState.CANCELLED],
    WorkflowState.DATA_READY:        [WorkflowState.DIAGNOSED, WorkflowState.CANCELLED],
    WorkflowState.DIAGNOSED:         [WorkflowState.PUBLISHED, WorkflowState.CANCELLED],
    WorkflowState.PUBLISHED:         [WorkflowState.FEEDBACK_PENDING],
    WorkflowState.FEEDBACK_PENDING:  [WorkflowState.PLAN_PENDING, WorkflowState.REVIEW_PENDING],
    WorkflowState.PLAN_PENDING:      [WorkflowState.APPROVAL_PENDING, WorkflowState.REVIEW_PENDING],
    WorkflowState.APPROVAL_PENDING:  [WorkflowState.IN_PROGRESS, WorkflowState.PLAN_PENDING],
    WorkflowState.IN_PROGRESS:       [WorkflowState.REVIEW_PENDING],
    WorkflowState.REVIEW_PENDING:    [WorkflowState.CLOSED, WorkflowState.PARTIAL, WorkflowState.UNRESOLVED, WorkflowState.ESCALATED],
    WorkflowState.PARTIAL:           [WorkflowState.REVIEW_PENDING, WorkflowState.CLOSED],
    WorkflowState.UNRESOLVED:        [WorkflowState.REVIEW_PENDING, WorkflowState.ESCALATED, WorkflowState.CLOSED],
    WorkflowState.ESCALATED:         [WorkflowState.REVIEW_PENDING, WorkflowState.CLOSED],
    WorkflowState.CLOSED:            [],
    WorkflowState.CANCELLED:         [],
}


# SLA 配置（小时）
SLA_HOURS = {
    "BLACK": 48,    # 黑灯 48h 升级
    "RED": 7 * 24,  # 红灯 7 天
    "APPROVAL": 2 * 24,  # 审批 2 工作日（按 48h 简化）
    "FEEDBACK": 7 * 24,  # 反馈 7 天
}


# ============================================================
# 三审批流（架构师 8.2）
# ============================================================

@dataclass
class ApprovalFlow:
    """审批流定义"""
    flow_type: str  # C / A / B
    subject_role: str  # 发起人角色
    approver_role: str  # 审批人角色
    cc_roles: list[str]  # 抄送角色
    sla_hours: int = 48  # 2 工作日
    allow_auto_approve: bool = True  # 默认同意（高风险事项除外）


APPROVAL_FLOWS: dict[str, ApprovalFlow] = {
    "C": ApprovalFlow(
        flow_type="C",
        subject_role="REP",
        approver_role="DISTRICT_MGR",
        cc_roles=["REGION_MGR", "ADMIN_DEPT"],
        sla_hours=SLA_HOURS["APPROVAL"],
    ),
    "A": ApprovalFlow(
        flow_type="A",
        subject_role="DISTRICT_MGR",
        approver_role="REGION_MGR",
        cc_roles=["ADMIN_DEPT"],
        sla_hours=SLA_HOURS["APPROVAL"],
    ),
    "B": ApprovalFlow(
        flow_type="B",
        subject_role="REGION_MGR",
        approver_role="BIG_REGION_MGR",
        cc_roles=["ADMIN_DEPT"],
        sla_hours=SLA_HOURS["APPROVAL"],
    ),
}


# ============================================================
# 状态转换
# ============================================================

def can_transition(current: str, target: str) -> bool:
    """检查状态转换是否合法"""
    return target in STATE_TRANSITIONS.get(current, [])


def transition(workflow_id: str, target: str, actor: Optional[str] = None,
               note: Optional[str] = None) -> dict[str, Any]:
    """执行状态转换

    返回更新后的 workflow 实例信息

    C2 阶段（2026-07-25 招待费聚焦）：转换成功后发布
    workflow.transition 业务事件，由 event_consumers 订阅处理。
    """
    with db_conn() as conn:
        result, case_id = transition_in_transaction(conn, workflow_id, target, actor, note)

    publish_transition(result, case_id)
    return result


def publish_transition(result: dict[str, Any], case_id: str) -> None:
    try:
        from services.event_bus import publish_event, EventType
        publish_event(
            EventType.WORKFLOW_TRANSITION,
            workflow_id=result["workflow_id"],
            case_id=case_id,
            actor=result["actor"],
            from_state=result["previous_state"],
            to_state=result["current_state"],
            reason=result["note"],
            metadata={"sla_deadline": result["sla_deadline"]},
        )
    except Exception as e:
        # 事件发布失败不应影响主流程
        logger.warning(f"发布 workflow.transition 事件失败: {e}")


def transition_in_transaction(conn, workflow_id: str, target: str, actor=None, note=None):
    cur = conn.execute(
        "SELECT * FROM workflow_instance WHERE id = ?",
        (workflow_id,)
    )
    row = cur.fetchone()
    if not row:
        raise ValueError(f"工作流实例不存在: {workflow_id}")

    current_state = row["state"]
    if not can_transition(current_state, target):
        raise ValueError(f"非法状态转换: {current_state} → {target}")

    # 计算 SLA 截止时间（针对需要 SLA 的状态）
    sla_deadline = None
    if target in [WorkflowState.PLAN_PENDING, WorkflowState.APPROVAL_PENDING,
                  WorkflowState.FEEDBACK_PENDING, WorkflowState.IN_PROGRESS]:
        sla_deadline = (datetime.now() + timedelta(hours=SLA_HOURS["APPROVAL"])).isoformat()

    conn.execute("""
        UPDATE workflow_instance
        SET state = ?, sla_deadline = ?, updated_at = ?
        WHERE id = ?
    """, (target, sla_deadline, datetime.now().isoformat(), workflow_id))

    # 审计事件（保留原有 audit_event 写入）
    conn.execute("""
        INSERT INTO audit_event (id, actor, action, resource, resource_id, purpose, occurred_at)
        VALUES (?, ?, 'TRANSITION', 'workflow', ?, ?, ?)
    """, (
        f"ae_{uuid.uuid4().hex[:12]}", actor or "system",
        workflow_id, f"{current_state}→{target}; note={note}",
        datetime.now().isoformat(),
    ))

    result = {
        "workflow_id": workflow_id,
        "previous_state": current_state,
        "current_state": target,
        "sla_deadline": sla_deadline,
        "actor": actor,
        "note": note,
    }

    return result, row["case_id"]


def get_workflow(workflow_id: str) -> Optional[dict[str, Any]]:
    """查询工作流实例"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM workflow_instance WHERE id = ?",
            (workflow_id,)
        )
        row = cur.fetchone()
        return dict(row) if row else None


def get_workflow_by_case(case_id: str) -> Optional[dict[str, Any]]:
    """按诊断卡查询工作流"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM workflow_instance WHERE case_id = ? ORDER BY created_at DESC LIMIT 1",
            (case_id,)
        )
        row = cur.fetchone()
        return dict(row) if row else None


def create_workflow(case_id: str, flow_type: str = "C",
                    template_version: str = "1.0.0", *,
                    initial_state: str = WorkflowState.DRAFT, connection=None) -> str:
    """为诊断卡创建工作流实例"""
    workflow_id = f"wf_{uuid.uuid4().hex[:12]}"
    with (db_conn() if connection is None else nullcontext(connection)) as conn:
        conn.execute("""
            INSERT INTO workflow_instance
            (id, case_id, template_version, state, flow_type, sla_deadline, escalated)
            VALUES (?, ?, ?, ?, ?, NULL, 0)
        """, (workflow_id, case_id, template_version, initial_state, flow_type))
    logger.info(f"创建工作流实例: {workflow_id} (case={case_id}, flow={flow_type})")
    return workflow_id


# ============================================================
# 审批处理
# ============================================================

def submit_for_approval(workflow_id: str, plan_id: Optional[str] = None,
                       is_high_risk: bool = False) -> dict[str, Any]:
    """提交审批

    - 进入 APPROVAL_PENDING 状态
    - 计算 SLA 截止时间
    - 多项目支撑 P0-3（2026-07-25）：通过 workflow_template_service 解析多级 stages
    - C1 阶段：基于 subject.position_type + 组织层级动态解析每级审批人
    - 高风险事项不适用默认同意
    - 兜底：模板/全局都未配置时回退到单步 APPROVAL_FLOWS
    """
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT flow_type, case_id FROM workflow_instance WHERE id = ?",
            (workflow_id,)
        )
        row = cur.fetchone()
        flow_type = row["flow_type"] if row and row["flow_type"] else "C"
        case_id = row["case_id"] if row else None

    # 优先：走多级模板（项目级 → 全局 → 硬编码兜底）
    resolved_flow = None
    stages: list[dict[str, Any]] = []
    template_source = "hardcoded"
    if case_id:
        try:
            from services.workflow_template_service import (
                resolve_flow_for_case,
                resolve_approvers_for_flow,
            )
            resolved_flow = resolve_flow_for_case(case_id)
            template_source = resolved_flow.source
            stages = resolve_approvers_for_flow(case_id, resolved_flow)
        except Exception as e:
            logger.warning(f"多级审批流解析失败 {workflow_id}：{e}，回退到单步硬编码")

    # 进入 APPROVAL_PENDING 状态
    sla_hours = (
        resolved_flow.stages[0].sla_hours
        if resolved_flow and resolved_flow.stages
        else SLA_HOURS["APPROVAL"]
    )
    result = transition(workflow_id, WorkflowState.APPROVAL_PENDING,
                       actor="system", note=f"submit for approval, flow={flow_type}, source={template_source}")

    # 兜底（无阶段时用原逻辑）
    if not stages:
        from services.approver_resolver import assign_approver_to_task
        flow = APPROVAL_FLOWS.get(flow_type, APPROVAL_FLOWS["C"])
        try:
            task_id = assign_approver_to_task(
                workflow_id=workflow_id,
                action="APPROVE_PLAN",
                due_at=(datetime.now() + timedelta(hours=flow.sla_hours)).isoformat(),
                priority="P0" if is_high_risk else "P1",
                payload={
                    "plan_id": plan_id,
                    "flow_type": flow.flow_type,
                    "is_high_risk": is_high_risk,
                    "allow_auto_approve": flow.allow_auto_approve and not is_high_risk,
                    "fallback_to_hardcoded": True,
                },
            )
            result["task_id"] = task_id
            result["fallback_to_hardcoded"] = True
        except Exception as e:
            logger.warning(f"动态审批人解析失败 {workflow_id}：{e}，回退固定角色 {flow.approver_role}")
            from services.task_service import create_task
            task_id = create_task(
                workflow_id=workflow_id,
                assignee_role=flow.approver_role,
                action="APPROVE_PLAN",
                due_at=(datetime.now() + timedelta(hours=flow.sla_hours)).isoformat(),
                priority="P0" if is_high_risk else "P1",
                payload={
                    "plan_id": plan_id,
                    "flow_type": flow.flow_type,
                    "is_high_risk": is_high_risk,
                    "allow_auto_approve": flow.allow_auto_approve and not is_high_risk,
                    "approver_resolution_failed": True,
                },
            )
            result["task_id"] = task_id
            result["fallback_to_hardcoded"] = True
    else:
        # 多级阶段：为每级创建 task
        from services.task_service import create_task
        created_tasks = []
        for stage in stages:
            stage_due_at = (
                datetime.now() + timedelta(hours=stage.get("sla_hours", 48))
            ).isoformat()
            try:
                task_id = create_task(
                    workflow_id=workflow_id,
                    assignee_role=stage["approver_role"],
                    assignee_person_id=stage.get("person_id"),
                    action="APPROVE_PLAN",
                    due_at=stage_due_at,
                    priority="P0" if is_high_risk else "P1",
                    payload={
                        "plan_id": plan_id,
                        "flow_type": flow_type,
                        "is_high_risk": is_high_risk,
                        "allow_auto_approve": stage.get("allow_auto_approve", True) and not is_high_risk,
                        "stage_order": stage.get("stage_order"),
                        "stage_name": stage.get("stage_name"),
                        "template_id": resolved_flow.template_id if resolved_flow else None,
                        "template_source": template_source,
                    },
                )
                created_tasks.append({
                    "task_id": task_id,
                    "stage_order": stage.get("stage_order"),
                    "stage_name": stage.get("stage_name"),
                    "assignee_person_id": stage.get("person_id"),
                })
            except Exception as e:
                logger.error(f"创建阶段任务失败 order={stage.get('stage_order')}: {e}")
        result["tasks"] = created_tasks
        result["task_id"] = created_tasks[0]["task_id"] if created_tasks else None
        result["template_source"] = template_source
        result["template_id"] = resolved_flow.template_id if resolved_flow else None
        result["total_stages"] = len(stages)
        # 标记 hardcoded 兜底（template_id 为空字符串）
        if template_source == "hardcoded":
            result["fallback_to_hardcoded"] = True

    # 发布业务事件（C2 阶段）
    try:
        from services.event_bus import publish_event, EventType
        publish_event(
            EventType.WORKFLOW_APPROVAL_SUBMITTED,
            workflow_id=workflow_id,
            actor="system",
            task_id=result.get("task_id"),
            reason=f"flow={flow_type}; high_risk={is_high_risk}; template={template_source}",
            metadata={
                "flow_type": flow_type,
                "is_high_risk": is_high_risk,
                "plan_id": plan_id,
                "template_source": template_source,
                "total_stages": len(stages) if stages else 1,
            },
        )
        # 同时发布 task.created 事件（让 SLA watcher 记录）
        if result.get("task_id"):
            publish_event(
                EventType.TASK_CREATED,
                workflow_id=workflow_id,
                task_id=result["task_id"],
                metadata={"action": "APPROVE_PLAN", "flow_type": flow_type},
            )
    except Exception as e:
        logger.warning(f"发布 approval_submitted 事件失败: {e}")

    return result


def approve(workflow_id: str, approver: str, comment: Optional[str] = None) -> dict[str, Any]:
    """审批通过"""
    result = transition(workflow_id, WorkflowState.IN_PROGRESS,
                       actor=approver, note=f"approved; {comment}")
    # 关闭相关待办
    from services.task_service import complete_task_by_workflow
    complete_task_by_workflow(workflow_id, approver, "APPROVED")
    # 发布事件
    try:
        from services.event_bus import publish_event, EventType
        publish_event(
            EventType.WORKFLOW_APPROVED,
            workflow_id=workflow_id,
            actor=approver,
            reason=comment,
        )
    except Exception as e:
        logger.warning(f"发布 workflow.approved 事件失败: {e}")
    return result


def reject(workflow_id: str, approver: str, reason: str) -> dict[str, Any]:
    """打回重写（回到 PLAN_PENDING，SLA 重计时）"""
    result = transition(workflow_id, WorkflowState.PLAN_PENDING,
                       actor=approver, note=f"rejected: {reason}")
    from services.task_service import complete_task_by_workflow
    complete_task_by_workflow(workflow_id, approver, "REJECTED")
    # 发布事件
    try:
        from services.event_bus import publish_event, EventType
        publish_event(
            EventType.WORKFLOW_REJECTED,
            workflow_id=workflow_id,
            actor=approver,
            reason=reason,
        )
    except Exception as e:
        logger.warning(f"发布 workflow.rejected 事件失败: {e}")
    return result


# ============================================================
# SLA 监控与升级
# ============================================================

def check_sla_breach() -> list[dict[str, Any]]:
    """检查所有超时工作流"""
    now = datetime.now().isoformat()
    breached = []
    with db_conn() as conn:
        cur = conn.execute("""
            SELECT * FROM workflow_instance
            WHERE sla_deadline IS NOT NULL
              AND sla_deadline < ?
              AND state NOT IN ('CLOSED', 'CANCELLED')
        """, (now,))
        for row in cur.fetchall():
            breached.append(dict(row))
    return breached


def escalate(workflow_id: str, reason_code: str, target_role: Optional[str] = None) -> dict[str, Any]:
    """升级工作流（架构师 8.2 自动升级）

    C1 阶段（2026-07-25 招待费聚焦）：优先用 approver_resolver 动态解析
    升级目标（按 subject 组织链向上 1 级）；失败时回退到传入的 target_role。
    """
    with db_conn() as conn:
        conn.execute("""
            UPDATE workflow_instance SET escalated = 1, updated_at = ?
            WHERE id = ?
        """, (datetime.now().isoformat(), workflow_id))

    # 动态解析升级目标人（C1 阶段）
    assignee_person_id: Optional[str] = None
    assignee_role_final: str = target_role or "BIG_REGION_MGR"
    try:
        from services.approver_resolver import resolve_approver_for_workflow
        approver = resolve_approver_for_workflow(workflow_id)
        if approver.person_id and approver.source == "resolved":
            assignee_person_id = approver.person_id
            assignee_role_final = approver.role
    except Exception as e:
        logger.warning(f"升级动态解析失败 {workflow_id}：{e}，使用 target_role={target_role}")

    # 创建升级待办给上级
    from services.task_service import create_task
    create_task(
        workflow_id=workflow_id,
        assignee_role=assignee_role_final,
        assignee_person_id=assignee_person_id,
        action="ESCALATION_REVIEW",
        due_at=(datetime.now() + timedelta(hours=24)).isoformat(),
        priority="P0",
        payload={"reason_code": reason_code, "escalated_from": workflow_id},
    )

    # 发布升级事件（C2 阶段）
    try:
        from services.event_bus import publish_event, EventType
        publish_event(
            EventType.WORKFLOW_ESCALATED,
            workflow_id=workflow_id,
            reason=reason_code,
            metadata={
                "target_role": assignee_role_final,
                "assignee_person_id": assignee_person_id,
            },
        )
    except Exception as e:
        logger.warning(f"发布 workflow.escalated 事件失败: {e}")

    return {"workflow_id": workflow_id, "escalated": True, "reason_code": reason_code, "assignee_person_id": assignee_person_id}


# ============================================================
# 业务事件发布（C2 阶段）
# ============================================================

def publish_workflow_event(event_type: str, **kwargs) -> Optional[str]:
    """统一的 workflow 业务事件发布入口"""
    try:
        from services.event_bus import publish_event
        return publish_event(event_type, **kwargs)
    except Exception as e:
        logger.warning(f"发布 {event_type} 事件失败: {e}")
        return None


def auto_approve_overdue() -> int:
    """自动同意超时待审批（默认同意机制，2 工作日）

    高风险事项除外（payload.is_high_risk == True）
    返回自动同意的数量
    """
    from services.task_service import list_pending_tasks, complete_task
    pending = list_pending_tasks(action="APPROVE_PLAN")
    count = 0
    now = datetime.now()
    for task in pending:
        if not task.get("due_at"):
            continue
        try:
            due = datetime.fromisoformat(task["due_at"].replace("Z", "+00:00"))
        except Exception:
            continue
        if now < due:
            continue
        # 检查是否高风险
        payload = json.loads(task.get("payload") or "{}")
        if payload.get("is_high_risk"):
            continue  # 高风险事项不自动同意
        if not payload.get("allow_auto_approve", True):
            continue
        # 自动同意
        complete_task(task["id"], "system", "AUTO_APPROVED")
        # 推进工作流
        wf_id = task.get("workflow_id")
        if wf_id:
            try:
                transition(wf_id, WorkflowState.IN_PROGRESS, actor="system",
                          note="auto-approved due to SLA breach")
                count += 1
            except Exception as e:
                logger.warning(f"自动同意后状态推进失败 {wf_id}: {e}")
    if count:
        logger.info(f"自动同意超时审批 {count} 个")
    return count


# ============================================================
# 闭环判定（架构师 8.4）
# ============================================================

def judge_closure(attainment: float, signal_cleared: bool) -> str:
    """闭环判定

    - CLOSED: 预警消除 + 量化目标达成（attainment >= 1.0）
    - PARTIAL: 部分达成，剩余滚入下月（0 < attainment < 1.0）
    - UNRESOLVED: 未消除/未达成（attainment = 0 或信号未消除）
    """
    if attainment >= 1.0 and signal_cleared:
        return WorkflowState.CLOSED
    if 0 < attainment < 1.0:
        return WorkflowState.PARTIAL
    return WorkflowState.UNRESOLVED


def close_case(workflow_id: str, attainment: float, signal_cleared: bool,
               reviewer: str, comment: Optional[str] = None) -> dict[str, Any]:
    """次月复核闭环"""
    closure = judge_closure(attainment, signal_cleared)
    result = transition(workflow_id, closure, actor=reviewer,
                       note=f"review: attainment={attainment}, cleared={signal_cleared}; {comment}")
    # 发布闭环事件（C2 阶段）
    try:
        from services.event_bus import publish_event, EventType
        publish_event(
            EventType.WORKFLOW_CLOSED,
            workflow_id=workflow_id,
            actor=reviewer,
            reason=comment,
            metadata={"closure_status": closure, "attainment": attainment, "signal_cleared": signal_cleared},
        )
    except Exception as e:
        logger.warning(f"发布 workflow.closed 事件失败: {e}")
    return {**result, "closure_status": closure, "attainment": attainment}


# ============================================================
# 反馈后自动推进（MVP 补全）
# ============================================================

def advance_after_feedback(workflow_id: str, actor: str,
                           has_appeal: bool = False) -> dict[str, Any]:
    """反馈提交后自动推进到 PLAN_PENDING

    流程：FEEDBACK_PENDING → PLAN_PENDING
    如果有申诉，则等申诉裁决后再推进。
    """
    wf = get_workflow(workflow_id)
    if not wf:
        raise ValueError(f"工作流实例不存在: {workflow_id}")

    if wf["state"] != WorkflowState.FEEDBACK_PENDING:
        return {"workflow_id": workflow_id, "skipped": True,
                "reason": f"当前状态 {wf['state']}，非 FEEDBACK_PENDING"}

    if has_appeal:
        # 有申诉时不自动推进，等裁决
        return {"workflow_id": workflow_id, "skipped": True,
                "reason": "存在申诉，等待裁决"}

    result = transition(workflow_id, WorkflowState.PLAN_PENDING,
                       actor=actor, note="反馈提交后自动推进到计划阶段")
    return result
