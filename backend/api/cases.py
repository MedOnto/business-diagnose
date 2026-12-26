"""诊断卡 API - 诊断卡 + 证据包 + 申诉 + 改进计划 + 复核

架构师方案 11.2-11.3：
- 11.2 诊断卡发布：list / detail / publish
- 11.3 工作流与月度闭环：申诉 / 改进计划 / 次月复核
- 11.4 证据包结构：result / evidence / provenance / humanReviewRequired / traceId
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from loguru import logger

from models.database import db_conn
from models.schemas import (
    AppealCreate,
    CasePublishRequest,
    CaseReviewRequest,
    ImprovementPlanCreate,
    ManualLabelRequest,
    WorkflowState,
)
from services.audit_service import AuditEventType, log_audit
from services.event_bus import publish_event
from services.iam import Permission, can_view_case
from services.task_service import create_task
from services.workflow_engine import (
    create_workflow, get_workflow_by_case, publish_transition, transition, transition_in_transaction,
)
from utils.jwt_auth import UserContext, current_user, require_permission

router = APIRouter()


# ============================================================
# 端点
# ============================================================

@router.get("/cases", summary="诊断卡列表查询")
async def list_cases(
    run_id: Optional[str] = None,
    color: Optional[str] = None,
    subject_id: Optional[str] = None,
    status_filter: Optional[str] = None,
    project_version_id: Optional[str] = None,
    project_id: Optional[str] = None,
    q: Optional[str] = None,
    mismatch: bool = False,
    page: int = 1,
    size: int = 50,
    user: UserContext = Depends(current_user),
):
    """诊断卡列表查询（支持 run_id/color/subject_id/status/project_version_id 过滤）

    - project_version_id：SQL 级项目收敛（双保险：与 ABAC 行权限叠加）。
    - ABAC 权限过滤：对每个 case 调用 can_view_case，仅保留可见项。
    """
    # LEFT JOIN workflow_instance 关联 workflow_id；LEFT JOIN diagnostic_signal 取主灯色
    sql = """
        SELECT dc.*,
               wi.id AS workflow_id,
               wi.state AS workflow_state,
               wi.sla_deadline AS workflow_sla_deadline,
               wi.escalated AS workflow_escalated,
               (SELECT ds.color FROM diagnostic_signal ds
                WHERE ds.run_id = dc.run_id AND ds.subject_id = dc.subject_id
                ORDER BY CASE ds.color WHEN 'BLACK' THEN 0 WHEN 'RED' THEN 1
                                       WHEN 'YELLOW' THEN 2 ELSE 3 END
                LIMIT 1) AS color
        FROM diagnostic_case dc
        LEFT JOIN workflow_instance wi ON wi.id = (
            SELECT w.id FROM workflow_instance w WHERE w.case_id = dc.id
            ORDER BY w.created_at DESC, w.id DESC LIMIT 1
        )
        WHERE 1=1
    """
    params: list[Any] = []
    if run_id:
        sql += " AND dc.run_id = ?"
        params.append(run_id)
    if project_version_id:
        sql += " AND dc.run_id IN (SELECT id FROM diagnostic_run WHERE project_version_id = ?)"
        params.append(project_version_id)
    if project_id:
        sql += """ AND dc.run_id IN (
            SELECT r.id FROM diagnostic_run r JOIN project_version pv ON pv.id = r.project_version_id
            WHERE pv.project_id = ?
        )"""
        params.append(project_id)
    keyword = q.strip() if q else ""
    if keyword:
        sql += " AND (INSTR(LOWER(dc.id), ?) > 0 OR INSTR(LOWER(dc.case_code), ?) > 0)"
        params.extend((keyword.lower(), keyword.lower()))
    if subject_id:
        sql += " AND dc.subject_id = ?"
        params.append(subject_id)
    if status_filter:
        sql += " AND dc.status = ?"
        params.append(status_filter)
    sql += " ORDER BY dc.created_at DESC, dc.id DESC"

    with db_conn() as conn:
        cur = conn.execute(sql, params)
        rows = [dict(r) for r in cur.fetchall()]

    # ABAC 权限过滤
    visible: list[dict[str, Any]] = []
    for c in rows:
        try:
            ok, _ = can_view_case(
                user,
                case_subject_id=c.get("subject_id"),
                case_org_id=c.get("org_id"),
                case_org_level=c.get("org_level"),
            )
        except Exception:
            ok = False
        if ok:
            visible.append(c)

    counts = {lamp: 0 for lamp in ("GREEN", "YELLOW", "RED", "BLACK")}
    filtered = []
    for row in visible:
        lamp = row["color"] or row.get("overall_color")
        row["color"] = lamp
        if lamp in counts:
            counts[lamp] += 1
        if (not color or lamp == color) and (not mismatch or (row.get("manual_color") and lamp != row["manual_color"])):
            filtered.append(row)

    size = max(1, min(size, 200))
    page = max(1, page)
    start = (page - 1) * size
    paged = filtered[start:start + size]
    return {"items": paged, "total": len(filtered), "page": page, "size": size, "color_counts": counts}


# ============================================================
# 跨域发现列表（v3.2 · 因果分析页）
# 必须在 /cases/{case_id} 之前注册，否则会被 {case_id} 吃掉
# 支持 subject_id / period / finding_type 过滤
# ============================================================

@router.get("/cases/cross-domain-findings", summary="跨域发现列表（v3.2 · 因果分析页）")
async def list_cross_domain_findings(
    subject_id: Optional[str] = None,
    period: Optional[str] = None,
    finding_type: Optional[str] = None,
    limit: int = 50,
    user: UserContext = Depends(current_user),
):
    """跨域发现列表：因果分析页（CausalPage）专用。

    支持：
    - subject_id：按主体过滤（用于个人因果视图）
    - period：按期间过滤（YYYY-MM 或 YYYY-Qn）
    - finding_type：D1_D2_CORRELATION / D2_D4_CORRELATION / D2_INTRA / D4_COMPLIANCE ...
    - limit：最大返回条数（默认 50）
    """
    if limit <= 0 or limit > 500:
        limit = 50

    where_clauses: list[str] = ["1=1"]
    params: list[Any] = []
    if subject_id:
        where_clauses.append("cdf.subject_id = ?")
        params.append(subject_id)
    if period:
        where_clauses.append("dr.period = ?")
        params.append(period)
    if finding_type:
        where_clauses.append("cdf.finding_type = ?")
        params.append(finding_type)

    sql = f"""
        SELECT cdf.*, dr.period AS run_period
        FROM cross_domain_finding cdf
        LEFT JOIN diagnostic_run dr ON dr.id = cdf.run_id
        WHERE {' AND '.join(where_clauses)}
        ORDER BY cdf.confidence DESC, cdf.created_at DESC
        LIMIT ?
    """
    params.append(limit)

    items: list[dict[str, Any]] = []
    with db_conn() as conn:
        cur = conn.execute(sql, params)
        for r in cur.fetchall():
            row = dict(r)
            try:
                sig_ids = json.loads(row.get("signal_ids") or "[]")
            except Exception:
                sig_ids = []
            try:
                evidence_obj = json.loads(row.get("evidence") or "{}")
            except Exception:
                evidence_obj = {}
            items.append({
                "id": row.get("id"),
                "run_id": row.get("run_id"),
                "subject_id": row.get("subject_id"),
                "period": row.get("run_period"),
                "signal_ids": sig_ids,
                "hypothesis": row.get("hypothesis"),
                "lag": row.get("lag"),
                "confidence": row.get("confidence"),
                "finding_type": row.get("finding_type"),
                "evidence": evidence_obj,
                "created_at": row.get("created_at"),
            })

        # 按 finding_type 聚合
        by_type: dict[str, int] = {}
        for it in items:
            t = it.get("finding_type") or "UNKNOWN"
            by_type[t] = by_type.get(t, 0) + 1

    return {
        "total": len(items),
        "period": period,
        "by_type": by_type,
        "items": items,
    }


@router.get("/cases/my-cards", summary="我的诊断卡")
async def my_cards(
    color: Optional[str] = None,
    status_filter: Optional[str] = None,
    project_id: Optional[str] = None,
    q: Optional[str] = None,
    page: int = 1,
    size: int = 50,
    user: UserContext = Depends(current_user),
):
    """我的诊断卡：按当前用户关联的 subject_id 或 task.assignee 过滤

    查询逻辑：
    1. 查找 user.user_id 作为 subject_id 的诊断卡
    2. 查找 user.user_id 作为 task.assignee 的诊断卡
    3. 合并去重
    4. project_id：SQL 级项目收敛（diagnostic_run.project_version_id → project_version.project_id）
    """
    sql = """
        SELECT DISTINCT dc.*,
               wi.id AS workflow_id,
               wi.state AS workflow_state,
               wi.sla_deadline AS workflow_sla_deadline,
               wi.escalated AS workflow_escalated,
               (SELECT ds.color FROM diagnostic_signal ds
                WHERE ds.run_id = dc.run_id AND ds.subject_id = dc.subject_id
                ORDER BY CASE ds.color WHEN 'BLACK' THEN 0 WHEN 'RED' THEN 1
                                       WHEN 'YELLOW' THEN 2 ELSE 3 END
                LIMIT 1) AS color
        FROM diagnostic_case dc
        LEFT JOIN workflow_instance wi ON wi.id = (
            SELECT w.id FROM workflow_instance w WHERE w.case_id = dc.id
            ORDER BY w.created_at DESC, w.id DESC LIMIT 1
        )
        WHERE (dc.subject_id = ?
           OR dc.id IN (SELECT DISTINCT case_id FROM task WHERE assignee = ?))
    """
    params: list[Any] = [user.user_id, user.user_id]
    if project_id:
        sql += """ AND dc.run_id IN (
            SELECT id FROM diagnostic_run
            WHERE project_version_id IN (SELECT id FROM project_version WHERE project_id = ?)
        )"""
        params.append(project_id)
    keyword = q.strip() if q else ""
    if keyword:
        sql += " AND (INSTR(LOWER(dc.id), ?) > 0 OR INSTR(LOWER(dc.case_code), ?) > 0)"
        params.extend((keyword.lower(), keyword.lower()))
    if status_filter:
        sql += " AND dc.status = ?"
        params.append(status_filter)
    sql += " ORDER BY dc.created_at DESC"

    with db_conn() as conn:
        cur = conn.execute(sql, params)
        rows = [dict(r) for r in cur.fetchall()]

    for row in rows:
        row["color"] = row["color"] or row.get("overall_color")
    if color:
        rows = [row for row in rows if row["color"] == color]

    size = max(1, min(size, 200))
    page = max(1, page)
    start = (page - 1) * size
    paged = rows[start:start + size]
    return {"items": paged, "total": len(rows), "page": page, "size": size}


@router.get("/cases/{case_id}", summary="诊断卡详情")
async def get_case(
    case_id: str,
    user: UserContext = Depends(current_user),
):
    """诊断卡详情（含 signals/workflow/tasks 关联）"""
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM diagnostic_case WHERE id = ?", (case_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="诊断卡不存在")
        case = dict(row)

        # ABAC 检查
        try:
            ok, reason = can_view_case(
                user,
                case_subject_id=case.get("subject_id"),
                case_org_id=case.get("org_id"),
                case_org_level=case.get("org_level"),
            )
        except Exception as e:
            ok = False
            reason = str(e)
        if not ok:
            raise HTTPException(status_code=403, detail=f"无权查看此诊断卡: {reason}")

        # 关联 signals（通过 run_id）
        cur = conn.execute(
            "SELECT * FROM diagnostic_signal WHERE run_id = ?",
            (case["run_id"],),
        )
        signals = [dict(r) for r in cur.fetchall()]

        # 关联 workflow
        cur = conn.execute(
            "SELECT * FROM workflow_instance WHERE case_id = ?",
            (case_id,),
        )
        wf_row = cur.fetchone()
        workflow = dict(wf_row) if wf_row else None

        # 关联 tasks
        cur = conn.execute(
            "SELECT * FROM task WHERE case_id = ?",
            (case_id,),
        )
        tasks = [dict(r) for r in cur.fetchall()]

    return {**case, "signals": signals, "workflow": workflow, "tasks": tasks}


@router.get("/cases/{case_id}/evidence", summary="证据包（架构师 11.4 结构）")
async def get_case_evidence(
    case_id: str,
    user: UserContext = Depends(current_user),
):
    """证据包：result / evidence / provenance / humanReviewRequired / traceId"""
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM diagnostic_case WHERE id = ?", (case_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="诊断卡不存在")
        case = dict(row)

        # ABAC 检查
        try:
            ok, reason = can_view_case(
                user,
                case_subject_id=case.get("subject_id"),
                case_org_id=case.get("org_id"),
                case_org_level=case.get("org_level"),
            )
        except Exception as e:
            ok = False
            reason = str(e)
        if not ok:
            raise HTTPException(status_code=403, detail=f"无权查看此诊断卡: {reason}")

        run_id = case["run_id"]
        subject_id = case["subject_id"]
        run = conn.execute("SELECT org_snapshot_id, period FROM diagnostic_run WHERE id = ?", (run_id,)).fetchone()

        # signals
        cur = conn.execute(
            "SELECT * FROM diagnostic_signal WHERE run_id = ? AND subject_id = ?",
            (run_id, subject_id),
        )
        signals = [dict(r) for r in cur.fetchall()]

        metric_snapshots = _case_metric_snapshots(conn, case)

        # rule_executions
        cur = conn.execute(
            "SELECT * FROM rule_execution WHERE run_id = ? AND subject_id = ?",
            (run_id, subject_id),
        )
        rule_executions = [dict(r) for r in cur.fetchall()]

    color_priority = {"BLACK": 4, "RED": 3, "YELLOW": 2, "GREEN": 1}
    signal = max(signals, key=lambda row: color_priority.get(row["color"], 0), default={})
    max_color = signal.get("color")
    classification = signal.get("classification") or ("RISK" if max_color in ("RED", "BLACK") else "NORMAL")

    return {
        "result": {
            "level": max_color,
            "classification": classification,
        },
        "evidence": [
            {
                "metricId": s.get("metric_snapshot_id"),
                "snapshotId": s.get("metric_snapshot_id"),
                "ruleId": s.get("rule_execution_id"),
                "clause": s.get("classification"),
            }
            for s in signals
        ],
        "provenance": {
            "diagnosticRunId": case.get("run_id"),
            "orgSnapshotId": run["org_snapshot_id"] if run else None,
            "dataCutoff": run["period"] if run else None,
            "modelVersion": None,
        },
        "humanReviewRequired": any(s.get("color") in ("RED", "BLACK") for s in signals),
        "traceId": case.get("run_id"),
        # 附带原始明细便于前端展示
        "signals": signals,
        "metric_snapshots": metric_snapshots,
        "rule_executions": rule_executions,
    }


def _case_metric_snapshots(conn, case):
    if case.get("input_snapshot_ids") is None:
        query = "SELECT * FROM metric_snapshot WHERE run_id = ? AND subject_id = ?"
        return conn.execute(query, (case["run_id"], case["subject_id"])).fetchall()
    snapshot_ids = json.loads(case["input_snapshot_ids"])
    if not snapshot_ids:
        return []
    placeholders = ", ".join(["?"] * len(snapshot_ids))
    return conn.execute(
        f"SELECT * FROM metric_snapshot WHERE subject_id = ? AND id IN ({placeholders})",
        (case["subject_id"], *snapshot_ids),
    ).fetchall()


@router.post("/cases/{case_id}:publish", summary="发布诊断卡")
async def publish_case(
    case_id: str,
    req: CasePublishRequest,
    user: UserContext = Depends(require_permission(Permission.CASE_PUBLISH)),
):
    recipients = list(dict.fromkeys(req.recipients))
    with db_conn() as conn:
        row = conn.execute("SELECT * FROM diagnostic_case WHERE id = ?", (case_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="诊断卡不存在")

        workflow_id = _get_or_create_card_workflow(conn, case_id)
        if row["published_at"]:
            count = conn.execute(
                "SELECT COUNT(*) AS n FROM task WHERE workflow_id = ? AND action = 'confirm_card'",
                (workflow_id,),
            ).fetchone()["n"]
            return {"case_id": case_id, "status": row["status"], "workflow_id": workflow_id, "task_count": count}

        transitions = _start_card_feedback(conn, workflow_id, user.user_id)
        for recipient in recipients:
            create_task(
                workflow_id=workflow_id, assignee_role=recipient, action="confirm_card",
                case_id=case_id, payload={"case_id": case_id, "recipients": recipients}, connection=conn,
            )
        conn.execute(
            "UPDATE diagnostic_case SET status = ?, workflow_state = ?, published_at = ? WHERE id = ?",
            ("PUBLISHED", WorkflowState.FEEDBACK_PENDING, datetime.now().isoformat(), case_id),
        )

    for result in transitions:
        publish_transition(result, case_id)

    # 发布事件
    try:
        publish_event(
            "DiagnosticCasePublished",
            producer="cases_api",
            subject_ref=case_id,
            summary={"case_id": case_id, "recipients": req.recipients},
        )
    except Exception as e:
        logger.warning(f"发布 DiagnosticCasePublished 事件失败: {e}")

    # 写审计
    try:
        log_audit(
            event_type=AuditEventType.CASE_PUBLISHED,
            actor=user.user_id,
            action="publish_case",
            target_type="diagnostic_case",
            target_id=case_id,
        )
    except Exception as e:
        logger.warning(f"写审计失败: {e}")

    return {
        "case_id": case_id,
        "status": "PUBLISHED",
        "workflow_id": workflow_id,
        "task_count": len(recipients),
    }


def _get_or_create_card_workflow(conn, case_id):
    row = conn.execute(
        "SELECT id FROM workflow_instance WHERE case_id = ? ORDER BY created_at DESC, id DESC LIMIT 1",
        (case_id,),
    ).fetchone()
    if row:
        return row["id"]
    return create_workflow(case_id, initial_state=WorkflowState.DIAGNOSED, connection=conn)


def _start_card_feedback(conn, workflow_id, actor):
    state = conn.execute("SELECT state FROM workflow_instance WHERE id = ?", (workflow_id,)).fetchone()["state"]
    path = (WorkflowState.DRAFT, WorkflowState.DATA_READY, WorkflowState.DIAGNOSED,
            WorkflowState.PUBLISHED, WorkflowState.FEEDBACK_PENDING)
    if state not in path:
        raise HTTPException(status_code=409, detail="当前工作流状态不可发布")
    transitions = []
    for target in path[path.index(state) + 1:]:
        result, _ = transition_in_transaction(conn, workflow_id, target, actor, "发布诊断卡")
        transitions.append(result)
    return transitions


@router.post("/cases/{case_id}/appeals", summary="提交申诉")
async def create_appeal(
    case_id: str,
    req: AppealCreate,
    user: UserContext = Depends(require_permission(Permission.CASE_APPEAL)),
):
    """提交申诉并复用该诊断卡的工作流。"""
    appeal_id = f"app_{uuid.uuid4().hex[:12]}"
    now = datetime.now().isoformat()

    transitions = []
    with db_conn() as conn:
        # 校验 case 存在
        cur = conn.execute("SELECT * FROM diagnostic_case WHERE id = ?", (case_id,))
        case_row = cur.fetchone()
        if not case_row:
            raise HTTPException(status_code=404, detail="诊断卡不存在")
        case_row = dict(case_row)
        prior_status = case_row["status"]

        # 修复：DRAFT 状态的 case 先自动发布
        if prior_status == "DRAFT":
            conn.execute(
                "UPDATE diagnostic_case SET status = ?, published_at = ? WHERE id = ?",
                ("PUBLISHED", now, case_id),
            )
            logger.info(f"申诉触发自动发布: case={case_id}")

        conn.execute(
            """
            INSERT INTO appeal
            (id, case_id, appellant, reason, evidence, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                appeal_id, case_id, req.appellant, req.reason,
                json.dumps(req.evidence or [], ensure_ascii=False),
                "APPEALED", now,
            ),
        )

        workflow_id = _get_or_create_card_workflow(conn, case_id)
        state = conn.execute("SELECT state FROM workflow_instance WHERE id = ?", (workflow_id,)).fetchone()["state"]
        if state in (WorkflowState.DRAFT, WorkflowState.DATA_READY, WorkflowState.DIAGNOSED, WorkflowState.PUBLISHED):
            transitions = _start_card_feedback(conn, workflow_id, user.user_id)
            state = WorkflowState.FEEDBACK_PENDING
        conn.execute(
            "UPDATE diagnostic_case SET status = ?, workflow_state = ? WHERE id = ?",
            ("FEEDBACK_PENDING", state, case_id),
        )
        create_task(
            workflow_id=workflow_id, assignee_role="manager", action="decide_appeal",
            case_id=case_id, payload={"appeal_id": appeal_id, "case_id": case_id}, connection=conn,
        )

    for result in transitions:
        publish_transition(result, case_id)

    # 发布事件
    try:
        publish_event(
            "AppealSubmitted",
            producer="cases_api",
            subject_ref=case_id,
            summary={"appeal_id": appeal_id, "case_id": case_id},
        )
    except Exception as e:
        logger.warning(f"发布 AppealSubmitted 事件失败: {e}")

    # 写审计
    try:
        log_audit(
            event_type=AuditEventType.APPEAL_SUBMITTED,
            actor=user.user_id,
            action="submit_appeal",
            target_type="appeal",
            target_id=appeal_id,
        )
    except Exception as e:
        logger.warning(f"写审计失败: {e}")

    return {"appeal_id": appeal_id, "status": "APPEALED"}


@router.get("/appeals/list", summary="申诉管理列表（4 Tab 业务视图）")
async def list_appeals(
    tab: Optional[str] = "pending",
    page: int = 1,
    size: int = 20,
    user: UserContext = Depends(current_user),
):
    """申诉列表（AppealsPage 4 Tab 业务视图 · 实质化）

    tab 取值：
    - pending      待裁决（case 有 appeal.status='APPEALED' 且当前用户是 manager 角色）
    - mine         我提交的（当前 user.user_id 出现在 appeal.appellant 或 appeal.created_by）
    - decided      我裁决的（appeal.decided_by == user.user_id）
    - all          全部历史（受 ABAC CASE_READ_ALL 限制）

    权限：所有登录用户可访问 pending/mine；decided/all 需 case:read_all 或 case:decide_appeal
    """
    offset = (page - 1) * size
    perms = set(user.permissions) | set(user.roles)

    where_clauses = ["a.status IN ('APPEALED', 'APPROVED', 'REJECTED', 'PARTIAL')"]
    params: list[Any] = []

    if tab == "pending":
        # 待我裁决：申诉中（APPEALED）且我有 decide 权限
        if not (Permission.CASE_DECIDE_APPEAL in perms or "management" in perms or "admin" in perms):
            # 无权限：返回空
            return {"items": [], "total": 0, "page": page, "size": size, "tab": tab}
        where_clauses[0] = "a.status = 'APPEALED'"

    elif tab == "mine":
        # 我提交的（appeal 表无 meta 列，仅按 appellant 匹配）
        where_clauses.append("a.appellant = ?")
        params.append(user.user_id)

    elif tab == "decided":
        # 我裁决的
        where_clauses.append("a.decided_by = ?")
        params.append(user.user_id)

    elif tab == "all":
        # 全部历史：需 CASE_READ_ALL 权限
        if not (Permission.CASE_READ_ALL in perms or "admin" in perms or "management" in perms
                or "region_manager" in perms or "district_manager" in perms or "analyst" in perms
                or "compliance" in perms):
            return {"items": [], "total": 0, "page": page, "size": size, "tab": tab}

    else:
        raise HTTPException(status_code=400, detail=f"不支持的 tab: {tab}")

    where_sql = " AND ".join(where_clauses)

    with db_conn() as conn:
        # 列表：dc 仅有 subject_id；period 从 diagnostic_run 取
        cur = conn.execute(
            f"""
            SELECT a.*,
                   dc.subject_id, dc.status AS case_status,
                   dr.period
            FROM appeal a
            LEFT JOIN diagnostic_case dc ON dc.id = a.case_id
            LEFT JOIN diagnostic_run dr ON dr.id = dc.run_id
            WHERE {where_sql}
            ORDER BY a.created_at DESC
            LIMIT ? OFFSET ?
            """,
            params + [size, offset],
        )
        rows = [dict(r) for r in cur.fetchall()]

        # 总量
        cur = conn.execute(
            f"SELECT COUNT(*) AS c FROM appeal a WHERE {where_sql}", params
        )
        total = cur.fetchone()["c"]

    # 解析 evidence / decision 字段（可能是 JSON）
    for r in rows:
        for k in ("evidence", "meta"):
            v = r.get(k)
            if isinstance(v, str) and v.strip().startswith("{"):
                try:
                    r[k] = json.loads(v)
                except Exception:
                    pass

    return {"items": rows, "total": total, "page": page, "size": size, "tab": tab}


@router.get("/appeals/list/{appeal_id}", summary="申诉详情")
async def get_appeal_detail(
    appeal_id: str,
    user: UserContext = Depends(current_user),
):
    """申诉详情：含诊断卡摘要 + 证据链 + 申诉理由 + 裁决结果"""
    with db_conn() as conn:
        cur = conn.execute(
            """
            SELECT a.*,
                   dc.subject_id, dc.status AS case_status,
                   dr.period
            FROM appeal a
            LEFT JOIN diagnostic_case dc ON dc.id = a.case_id
            LEFT JOIN diagnostic_run dr ON dr.id = dc.run_id
            WHERE a.id = ?
            """,
            (appeal_id,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="申诉不存在")
        appeal = dict(row)

        # ABAC：是否能看这张诊断卡（基于 subject_id 推断 org）
        try:
            ok, _ = can_view_case(
                user,
                case_subject_id=appeal.get("subject_id"),
            )
        except Exception:
            ok = False
        if not ok:
            raise HTTPException(status_code=403, detail="无权查看此申诉关联诊断卡")

        # 取证据链（通过 run_id）
        cur = conn.execute(
            "SELECT * FROM diagnostic_signal WHERE run_id = (SELECT run_id FROM diagnostic_case WHERE id = ?)",
            (appeal["case_id"],),
        )
        appeal["signals"] = [dict(r) for r in cur.fetchall()]

        # 取诊断卡摘要
        cur = conn.execute("SELECT * FROM diagnostic_case WHERE id = ?", (appeal["case_id"],))
        case_row = cur.fetchone()
        if case_row:
            appeal["case"] = dict(case_row)
            appeal["case"]["period"] = appeal.get("period")
        else:
            # 兜底：诊断卡缺失（数据不一致）时，用申诉自身已 JOIN 的字段构建
            # 最小 case 对象，避免前端访问 detail.case 时读到 undefined 而崩溃。
            appeal["case"] = {
                "id": appeal.get("case_id"),
                "subject_id": appeal.get("subject_id"),
                "status": appeal.get("case_status"),
                "period": appeal.get("period"),
            }

    for k in ("evidence", "meta"):
        v = appeal.get(k)
        if isinstance(v, str) and v.strip().startswith("{"):
            try:
                appeal[k] = json.loads(v)
            except Exception:
                pass

    return appeal


@router.post("/cases/{case_id}/improvement-plans", summary="提交 SMART 改进计划")
async def create_improvement_plan(
    case_id: str,
    req: ImprovementPlanCreate,
    user: UserContext = Depends(require_permission(Permission.PLAN_CREATE)),
):
    """提交改进计划：写入 improvement_plan 表、为每个 action 写入 plan_action 表"""
    plan_id = f"plan_{uuid.uuid4().hex[:12]}"
    now = datetime.now().isoformat()

    with db_conn() as conn:
        # 校验 case 存在
        cur = conn.execute("SELECT * FROM diagnostic_case WHERE id = ?", (case_id,))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="诊断卡不存在")

        conn.execute(
            """
            INSERT INTO improvement_plan
            (id, case_id, owner, smart_items, due_at, approval_status, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan_id, case_id, req.owner,
                json.dumps(req.smart_items, ensure_ascii=False),
                req.due_at,
                "PENDING", "PENDING", now,
            ),
        )

        # 为每个 action 写入 plan_action 表
        for action in (req.actions or []):
            action_id = f"pa_{uuid.uuid4().hex[:12]}"
            conn.execute(
                """
                INSERT INTO plan_action
                (id, plan_id, target_metric, baseline, target, actual, checkpoint_at, note, created_at)
                VALUES (?, ?, ?, ?, ?, NULL, NULL, NULL, ?)
                """,
                (
                    action_id, plan_id,
                    action.get("target_metric"),
                    action.get("baseline"),
                    action.get("target"),
                    now,
                ),
            )

    # 发布事件
    try:
        publish_event(
            "ImprovementPlanSubmitted",
            producer="cases_api",
            subject_ref=case_id,
            summary={"plan_id": plan_id, "case_id": case_id},
        )
    except Exception as e:
        logger.warning(f"发布 ImprovementPlanSubmitted 事件失败: {e}")

    return {
        "plan_id": plan_id,
        "status": "PENDING",
        "action_count": len(req.actions or []),
    }


# ============================================================
# 改进计划管理（PlansPage 3 Tab 业务视图 · 实质化）
# ============================================================

@router.get("/plans/list", summary="改进计划列表（3 Tab 业务视图）")
async def list_plans(
    tab: Optional[str] = "mine",
    page: int = 1,
    size: int = 20,
    user: UserContext = Depends(current_user),
):
    """改进计划列表（PlansPage 3 Tab 业务视图 · K-2 随访闭环 · 实质化）

    tab 取值：
    - mine      我提交的（plan.owner == user.user_id）
    - pending   待我审批（plan.approval_status='PENDING' 且当前用户有 plan:approve 权限）
    - all       全部历史（受 ABAC 限制：需 plan:create / case:read_all）

    权限：mine - 所有人可看自己提交的；pending - 需 plan:approve；all - 需 plan:create 或 admin
    """
    offset = (page - 1) * size
    perms = set(user.permissions) | set(user.roles)

    where_clauses = ["1=1"]
    params: list[Any] = []

    if tab == "mine":
        # 我提交的
        where_clauses.append("p.owner = ?")
        params.append(user.user_id)

    elif tab == "pending":
        # 待我审批：approval_status = PENDING 且我有 approve 权限
        if not (
            Permission.PLAN_APPROVE in perms
            or "admin" in perms
            or "region_manager" in perms
            or "district_manager" in perms
        ):
            return {"items": [], "total": 0, "page": page, "size": size, "tab": tab}
        where_clauses.append("p.approval_status = 'PENDING'")

    elif tab == "all":
        # 全部历史：需 plan:create 或 governance
        if not (
            Permission.PLAN_CREATE in perms
            or "admin" in perms
            or Permission.GOVERNANCE_READ in perms
            or Permission.CASE_READ_ALL in perms
        ):
            return {"items": [], "total": 0, "page": page, "size": size, "tab": tab}

    else:
        raise HTTPException(status_code=400, detail=f"不支持的 tab: {tab}")

    where_sql = " AND ".join(where_clauses)

    with db_conn() as conn:
        cur = conn.execute(
            f"""
            SELECT p.id, p.case_id, p.owner, p.smart_items, p.due_at,
                   p.approval_status, p.approved_by, p.approved_at,
                   p.status, p.created_at, p.updated_at,
                   p.checkpoint_at, p.attainment_rate, p.signal_cleared,
                   dc.subject_id, dc.status AS case_status,
                   dr.period
            FROM improvement_plan p
            LEFT JOIN diagnostic_case dc ON dc.id = p.case_id
            LEFT JOIN diagnostic_run dr ON dr.id = dc.run_id
            WHERE {where_sql}
            ORDER BY p.created_at DESC
            LIMIT ? OFFSET ?
            """,
            params + [size, offset],
        )
        rows = [dict(r) for r in cur.fetchall()]

        cur = conn.execute(
            f"""
            SELECT COUNT(*) AS c
            FROM improvement_plan p
            LEFT JOIN diagnostic_case dc ON dc.id = p.case_id
            LEFT JOIN diagnostic_run dr ON dr.id = dc.run_id
            WHERE {where_sql}
            """,
            params,
        )
        total = cur.fetchone()["c"]

    # 解析 smart_items JSON
    for r in rows:
        v = r.get("smart_items")
        if isinstance(v, str) and v.strip().startswith("["):
            try:
                r["smart_items"] = json.loads(v)
            except Exception:
                pass

    return {"items": rows, "total": total, "page": page, "size": size, "tab": tab}


@router.get("/plans/list/{plan_id}", summary="改进计划详情")
async def get_plan_detail(
    plan_id: str,
    user: UserContext = Depends(current_user),
):
    """改进计划详情：含 SMART 5 项 + plan_action 检查点 + 关联诊断卡摘要"""
    with db_conn() as conn:
        cur = conn.execute(
            """
            SELECT p.*, dc.subject_id, dc.status AS case_status,
                   dr.period
            FROM improvement_plan p
            LEFT JOIN diagnostic_case dc ON dc.id = p.case_id
            LEFT JOIN diagnostic_run dr ON dr.id = dc.run_id
            WHERE p.id = ?
            """,
            (plan_id,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="改进计划不存在")
        plan = dict(row)

        # ABAC：是否能看
        try:
            ok, _ = can_view_case(
                user,
                case_subject_id=plan.get("subject_id"),
            )
        except Exception:
            ok = False
        if not ok:
            raise HTTPException(status_code=403, detail="无权查看此改进计划")

        # 取 plan_action
        cur = conn.execute(
            "SELECT * FROM plan_action WHERE plan_id = ? ORDER BY created_at ASC",
            (plan_id,),
        )
        plan["actions"] = [dict(r) for r in cur.fetchall()]

        # 取诊断卡摘要
        cur = conn.execute("SELECT * FROM diagnostic_case WHERE id = ?", (plan["case_id"],))
        case_row = cur.fetchone()
        if case_row:
            plan["case"] = dict(case_row)
            plan["case"]["period"] = plan.get("period")
        else:
            # 兜底：诊断卡缺失（数据不一致）时，用改进计划自身已 JOIN 的字段
            # 构建最小 case 对象，避免前端访问 detail.case 时读到 undefined 而崩溃。
            plan["case"] = {
                "id": plan.get("case_id"),
                "subject_id": plan.get("subject_id"),
                "status": plan.get("case_status"),
                "period": plan.get("period"),
            }

    # 解析 smart_items
    v = plan.get("smart_items")
    if isinstance(v, str) and v.strip().startswith("["):
        try:
            plan["smart_items"] = json.loads(v)
        except Exception:
            pass

    return plan


@router.post("/cases/{case_id}:review", summary="次月复核")
async def review_case(
    case_id: str,
    req: CaseReviewRequest,
    user: UserContext = Depends(require_permission(Permission.CASE_REVIEW)),
):
    """次月复核：写入 review 表、更新 case 状态、发布闭环事件"""
    review_id = f"rev_{uuid.uuid4().hex[:12]}"
    now = datetime.now().isoformat()
    # 当前月份（YYYY-MM）
    review_period = datetime.now().strftime("%Y-%m")

    with db_conn() as conn:
        # 校验 case 存在
        cur = conn.execute("SELECT * FROM diagnostic_case WHERE id = ?", (case_id,))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="诊断卡不存在")

        conn.execute(
            """
            INSERT INTO review
            (id, case_id, attainment, closure_status, review_period, reviewer, comment, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                review_id, case_id, req.attainment,
                req.closure_suggestion, review_period,
                user.user_id, req.comment, now,
            ),
        )

        # 更新 case 状态
        conn.execute(
            "UPDATE diagnostic_case SET status = ? WHERE id = ?",
            (req.closure_suggestion, case_id),
        )

    # 发布事件（按闭环类型）
    event_map = {
        "CLOSED": "CaseClosed",
        "PARTIAL": "CasePartiallyClosed",
        "UNRESOLVED": "CaseUnresolved",
    }
    event_name = event_map.get(req.closure_suggestion, "CaseClosed")
    try:
        publish_event(
            event_name,
            producer="cases_api",
            subject_ref=case_id,
            summary={
                "case_id": case_id,
                "review_id": review_id,
                "closure_status": req.closure_suggestion,
                "attainment": req.attainment,
            },
        )
    except Exception as e:
        logger.warning(f"发布 {event_name} 事件失败: {e}")

    # 写审计
    try:
        log_audit(
            event_type=AuditEventType.CASE_CLOSED,
            actor=user.user_id,
            action="review_case",
            target_type="diagnostic_case",
            target_id=case_id,
            metadata={"closure_status": req.closure_suggestion},
        )
    except Exception as e:
        logger.warning(f"写审计失败: {e}")

    return {
        "review_id": review_id,
        "case_id": case_id,
        "closure_status": req.closure_suggestion,
    }


# ============================================================
# M4 双轨人工对照（v2.0 影子试点）
# ============================================================

_VALID_COLORS = {"GREEN", "YELLOW", "RED", "BLACK"}
_COLOR_PRIORITY = {"BLACK": 4, "RED": 3, "YELLOW": 2, "GREEN": 1}


def _case_system_color(conn, run_id: str, subject_id: str) -> Optional[str]:
    """从 diagnostic_signal 取 case 的主灯色（最高优先级）"""
    cur = conn.execute(
        """
        SELECT color FROM diagnostic_signal
        WHERE run_id = ? AND subject_id = ?
        ORDER BY CASE color WHEN 'BLACK' THEN 0 WHEN 'RED' THEN 1
                             WHEN 'YELLOW' THEN 2 ELSE 3 END
        LIMIT 1
        """,
        (run_id, subject_id),
    )
    row = cur.fetchone()
    return row["color"] if row else None


@router.post("/cases/{case_id}:manual-label", summary="M4 双轨：人工标注灯色")
async def manual_label_case(
    case_id: str,
    req: ManualLabelRequest,
    user: UserContext = Depends(require_permission(Permission.CASE_MANUAL_LABEL)),
):
    """专家对诊断卡或单个 signal 标注人工灯色

    - 若 req.signal_id 提供：仅标注该 signal
    - 否则：标注整个 case（同时把 case 下所有 signal 的 manual_color 同步为该值）
    """
    if req.color not in _VALID_COLORS:
        raise HTTPException(
            status_code=400,
            detail=f"非法灯色: {req.color}，允许: {sorted(_VALID_COLORS)}",
        )

    now = datetime.now().isoformat()

    with db_conn() as conn:
        # 校验 case 存在
        cur = conn.execute("SELECT * FROM diagnostic_case WHERE id = ?", (case_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="诊断卡不存在")
        case = dict(row)

        # ABAC 检查
        try:
            ok, reason = can_view_case(
                user,
                case_subject_id=case.get("subject_id"),
                case_org_id=case.get("org_id"),
                case_org_level=case.get("org_level"),
            )
        except Exception as e:
            ok = False
            reason = str(e)
        if not ok:
            raise HTTPException(status_code=403, detail=f"无权标注此诊断卡: {reason}")

        if req.signal_id:
            # 标注单个 signal
            cur = conn.execute(
                "SELECT id FROM diagnostic_signal WHERE id = ? AND run_id = ?",
                (req.signal_id, case["run_id"]),
            )
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="signal 不存在或不属于此 case")
            conn.execute(
                """
                UPDATE diagnostic_signal
                SET manual_color = ?, manual_note = ?, manual_decided_by = ?, manual_decided_at = ?
                WHERE id = ?
                """,
                (req.color, req.note, user.user_id, now, req.signal_id),
            )
            target_id = req.signal_id
            target_type = "diagnostic_signal"
        else:
            # 标注整个 case + 同步所有 signal
            conn.execute(
                """
                UPDATE diagnostic_case
                SET manual_color = ?, manual_note = ?, manual_decided_by = ?, manual_decided_at = ?
                WHERE id = ?
                """,
                (req.color, req.note, user.user_id, now, case_id),
            )
            conn.execute(
                """
                UPDATE diagnostic_signal
                SET manual_color = ?, manual_note = ?, manual_decided_by = ?, manual_decided_at = ?
                WHERE run_id = ? AND subject_id = ?
                """,
                (req.color, req.note, user.user_id, now, case["run_id"], case["subject_id"]),
            )
            target_id = case_id
            target_type = "diagnostic_case"

    # 写审计
    try:
        log_audit(
            event_type=AuditEventType.CASE_PUBLISHED,  # 复用，event_type 枚举无 manual_label
            actor=user.user_id,
            action="manual_label",
            target_type=target_type,
            target_id=target_id,
            metadata={"color": req.color, "note": req.note},
        )
    except Exception as e:
        logger.warning(f"写审计失败: {e}")

    return {
        "case_id": case_id,
        "signal_id": req.signal_id,
        "manual_color": req.color,
        "manual_decided_by": user.user_id,
        "manual_decided_at": now,
    }


@router.get("/cases/{case_id}/comparison", summary="M4 双轨：人工 vs 系统对照")
async def get_case_comparison(
    case_id: str,
    user: UserContext = Depends(current_user),
):
    """获取诊断卡的系统灯色 vs 人工灯色对照详情

    返回：
    - system_color: 系统判定主灯色（来自 signal）
    - manual_color: 人工标注灯色（case 级别）
    - agreement: 是否一致（true/false）
    - signals: 每个 signal 的 system/manual 对照
    """
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM diagnostic_case WHERE id = ?", (case_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="诊断卡不存在")
        case = dict(row)

        # ABAC 检查
        try:
            ok, reason = can_view_case(
                user,
                case_subject_id=case.get("subject_id"),
                case_org_id=case.get("org_id"),
                case_org_level=case.get("org_level"),
            )
        except Exception as e:
            ok = False
            reason = str(e)
        if not ok:
            raise HTTPException(status_code=403, detail=f"无权查看: {reason}")

        cur = conn.execute(
            "SELECT * FROM diagnostic_signal WHERE run_id = ? AND subject_id = ?",
            (case["run_id"], case["subject_id"]),
        )
        signals = [dict(r) for r in cur.fetchall()]

    system_color = _case_system_color_local(case, signals)
    manual_color = case.get("manual_color")
    agreement = (
        system_color is not None
        and manual_color is not None
        and system_color == manual_color
    )

    return {
        "case_id": case_id,
        "subject_id": case.get("subject_id"),
        "system_color": system_color,
        "manual_color": manual_color,
        "manual_decided_by": case.get("manual_decided_by"),
        "manual_decided_at": case.get("manual_decided_at"),
        "manual_note": case.get("manual_note"),
        "agreement": agreement,
        "signals": [
            {
                "signal_id": s.get("id"),
                "domain": s.get("domain"),
                "system_color": s.get("color"),
                "manual_color": s.get("manual_color"),
                "manual_note": s.get("manual_note"),
                "agreement": s.get("color") == s.get("manual_color") if s.get("manual_color") else None,
            }
            for s in signals
        ],
    }


def _case_system_color_local(case: dict, signals: list[dict]) -> Optional[str]:
    """从 signals 列表取最高优先级灯色"""
    if not signals:
        return None
    sorted_signals = sorted(
        signals,
        key=lambda s: _COLOR_PRIORITY.get(s.get("color") or "", 0),
        reverse=True,
    )
    return sorted_signals[0].get("color")


# ============================================================
# 八段报告（v3.2 · 诊断卡详情"报告"视图）
# 段落：数据采集摘要 / 规则命中详情 / 跨域关联 / 根因假设 /
#      历史对比 / 改进建议 / 风险预警 / 沉淀索引
# ============================================================

# 段 5 灯色优先级
_RPT_COLOR_PRIORITY = {"BLACK": 4, "RED": 3, "YELLOW": 2, "GREEN": 1, None: 0}


@router.get("/cases/{case_id}/report-sections", summary="八段报告（v3.2 · 诊断卡详情）")
async def get_case_report_sections(
    case_id: str,
    user: UserContext = Depends(current_user),
):
    """八段标准化报告：供 CaseDetailPage "报告" Tab 渲染。

    段落结构（每段必含 status: ok|empty|warning；data 为段落数据）：
    - §1 data_collection    数据采集摘要（period、snapshot、batch、quality）
    - §2 rule_hits          规则命中详情（按 domain 聚合）
    - §3 cross_domain       跨域关联（cross_domain_finding 命中）
    - §4 root_cause         根因假设（基于 signals + findings 推导）
    - §5 historical_compare 历史对比（取最近 3 期的同 subject 灯色）
    - §6 improvement_suggest 改进建议（基于 findings + 历史闭环模板）
    - §7 risk_alert         风险预警（红黑灯 + 约束封顶）
    - §8 knowledge_index    沉淀索引（关联 knowledge + 审计入口）
    """
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM diagnostic_case WHERE id = ?", (case_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="诊断卡不存在")
        case = dict(row)

        # ABAC
        try:
            ok, reason = can_view_case(
                user,
                case_subject_id=case.get("subject_id"),
                case_org_id=case.get("org_id"),
                case_org_level=case.get("org_level"),
            )
        except Exception as e:
            ok, reason = False, str(e)
        if not ok:
            raise HTTPException(status_code=403, detail=f"无权查看: {reason}")

        run_id = case.get("run_id")
        subject_id = case.get("subject_id")

        # run + period
        cur = conn.execute("SELECT * FROM diagnostic_run WHERE id = ?", (run_id,))
        run_row = cur.fetchone()
        run = dict(run_row) if run_row else {}
        period = run.get("period") or ""

        # signals
        cur = conn.execute(
            "SELECT * FROM diagnostic_signal WHERE run_id = ? AND subject_id = ?",
            (run_id, subject_id),
        )
        signals = [dict(r) for r in cur.fetchall()]

        # rule_executions
        cur = conn.execute(
            "SELECT * FROM rule_execution WHERE run_id = ? AND subject_id = ?",
            (run_id, subject_id),
        )
        rule_executions = [dict(r) for r in cur.fetchall()]

        metric_snapshots = _case_metric_snapshots(conn, case)

        # cross_domain_finding
        cur = conn.execute(
            "SELECT * FROM cross_domain_finding WHERE run_id = ? AND (subject_id = ? OR subject_id IS NULL)",
            (run_id, subject_id),
        )
        findings = [dict(r) for r in cur.fetchall()]

        # 历史对比：取同 subject 最近 3 期的 signal 颜色
        cur = conn.execute(
            """
            SELECT dr.period AS period,
                   MAX(CASE ds.color WHEN 'BLACK' THEN 4 WHEN 'RED' THEN 3
                                     WHEN 'YELLOW' THEN 2 ELSE 1 END) AS severity
            FROM diagnostic_signal ds
            JOIN diagnostic_run dr ON dr.id = ds.run_id
            WHERE ds.subject_id = ? AND dr.id != ?
            GROUP BY dr.period
            ORDER BY dr.period DESC
            LIMIT 3
            """,
            (subject_id, run_id),
        )
        history_rows = cur.fetchall()
        severity_to_color = {4: "BLACK", 3: "RED", 2: "YELLOW", 1: "GREEN", None: None}
        history = [
            {"period": r["period"], "color": severity_to_color.get(r["severity"])}
            for r in history_rows
        ]

        # 审计（最近 5 条）
        cur = conn.execute(
            "SELECT * FROM audit_event WHERE target_id = ? ORDER BY occurred_at DESC LIMIT 5",
            (case_id,),
        )
        audit_recent = [dict(r) for r in cur.fetchall()]

    # ===== §1 数据采集摘要 =====
    snapshot_count = len(metric_snapshots)
    source_batch_ids = sorted({(m.get("source_batch_id") or "") for m in metric_snapshots if m.get("source_batch_id")})
    period_coverage = round(snapshot_count / 12 * 100, 1) if snapshot_count else 0.0
    if snapshot_count == 0:
        sec1_status = "empty"
    elif period_coverage < 60:
        sec1_status = "warning"
    else:
        sec1_status = "ok"
    sec1 = {
        "status": sec1_status,
        "data": {
            "case_id": case_id,
            "subject_id": subject_id,
            "period": period,
            "run_id": run_id,
            "model_version": run.get("model_version"),
            "run_status": run.get("status"),
            "snapshot_count": snapshot_count,
            "source_batch_count": len(source_batch_ids),
            "period_coverage_pct": period_coverage,
            "started_at": run.get("started_at"),
            "completed_at": run.get("completed_at"),
        },
    }

    # ===== §2 规则命中详情 =====
    rule_by_domain: dict[str, dict[str, Any]] = {}
    for s in signals:
        dom = s.get("domain") or "UNKNOWN"
        d = rule_by_domain.setdefault(dom, {
            "domain": dom,
            "signal_count": 0,
            "hit_count": 0,
            "max_color": None,
            "max_color_code": 0,
            "classifications": [],
            "response_levels": [],
        })
        d["signal_count"] += 1
        c = s.get("color")
        if c and _RPT_COLOR_PRIORITY.get(c, 0) >= _RPT_COLOR_PRIORITY.get(d["max_color"] or None, 0):
            d["max_color"] = c
            d["max_color_code"] = _RPT_COLOR_PRIORITY.get(c, 0)
        if s.get("classification"):
            d["classifications"].append(s.get("classification"))
        if s.get("response_level"):
            d["response_levels"].append(s.get("response_level"))
    sec2_status = "ok" if rule_by_domain else "empty"
    sec2 = {
        "status": sec2_status,
        "data": {
            "total_signals": len(signals),
            "total_rule_executions": len(rule_executions),
            "by_domain": list(rule_by_domain.values()),
        },
    }

    # ===== §3 跨域关联 =====
    sec3_items: list[dict[str, Any]] = []
    for f in findings:
        try:
            sig_ids = json.loads(f.get("signal_ids") or "[]")
        except Exception:
            sig_ids = []
        # 找到信号所属的 domain 集合
        sig_domains = sorted({
            (s.get("domain") or "?")
            for s in signals
            if s.get("id") in sig_ids
        })
        try:
            evidence_obj = json.loads(f.get("evidence") or "{}")
        except Exception:
            evidence_obj = {}
        sec3_items.append({
            "id": f.get("id"),
            "finding_type": f.get("finding_type"),
            "hypothesis": f.get("hypothesis"),
            "lag": f.get("lag"),
            "confidence": f.get("confidence"),
            "domains": sig_domains,
            "evidence": evidence_obj,
        })
    if not sec3_items:
        sec3_status = "empty"
    else:
        max_conf = max((it.get("confidence") or 0) for it in sec3_items)
        sec3_status = "ok" if max_conf >= 0.7 else "warning"
    sec3 = {
        "status": sec3_status,
        "data": {
            "count": len(sec3_items),
            "items": sec3_items,
        },
    }

    # ===== §4 根因假设 =====
    hypotheses: list[dict[str, Any]] = []
    for f in sorted(findings, key=lambda x: x.get("confidence") or 0, reverse=True)[:3]:
        hypotheses.append({
            "source_finding_id": f.get("id"),
            "statement": f.get("hypothesis"),
            "confidence": f.get("confidence"),
            "lag": f.get("lag"),
        })
    if not hypotheses and signals:
        # 退化方案：以最严重信号为单点根因
        sorted_sigs = sorted(
            signals, key=lambda s: _RPT_COLOR_PRIORITY.get(s.get("color") or None, 0), reverse=True
        )
        if sorted_sigs:
            top = sorted_sigs[0]
            hypotheses.append({
                "source_finding_id": None,
                "statement": f"单点触发：{top.get('domain')} 域 {top.get('color')} 灯，建议先排查此信号",
                "confidence": 0.5,
                "lag": "lag=0期",
            })
    sec4_status = "ok" if hypotheses else "empty"
    sec4 = {
        "status": sec4_status,
        "data": {
            "count": len(hypotheses),
            "items": hypotheses,
        },
    }

    # ===== §5 历史对比 =====
    history_sorted = sorted(history, key=lambda h: h.get("period") or "", reverse=True)
    sec5_status = "ok" if history_sorted else "empty"
    sec5 = {
        "status": sec5_status,
        "data": {
            "current_color": _case_system_color_local(case, signals),
            "history": history_sorted,
        },
    }

    # ===== §6 改进建议 =====
    suggestions: list[dict[str, Any]] = []
    # 模板 1：黑红灯 → 立刻复核
    for s in signals:
        if s.get("color") in ("RED", "BLACK"):
            suggestions.append({
                "priority": "P0" if s.get("color") == "BLACK" else "P1",
                "domain": s.get("domain"),
                "action": f"立即复核 {s.get('domain')} 域 {s.get('color')} 灯成因",
                "source": "rule_hit",
            })
    # 模板 2：跨域假设 → 联合排查
    for f in findings[:3]:
        suggestions.append({
            "priority": "P2",
            "domain": "CROSS",
            "action": f"联合排查：{f.get('hypothesis')}",
            "source": f"finding:{f.get('id')}",
        })
    if not suggestions:
        suggestions.append({
            "priority": "P3",
            "domain": "GENERAL",
            "action": "维持现状，纳入次月观察",
            "source": "default",
        })
    sec6_status = "ok" if any(x.get("priority") in ("P0", "P1") for x in suggestions) else "warning"
    sec6 = {
        "status": sec6_status,
        "data": {
            "count": len(suggestions),
            "items": suggestions,
        },
    }

    # ===== §7 风险预警 =====
    has_red_black = any(s.get("color") in ("RED", "BLACK") for s in signals)
    has_constraint = any(
        s.get("color") == "BLACK" and (s.get("domain") in ("D11", "D12"))
        for s in signals
    )
    alerts: list[dict[str, Any]] = []
    if has_red_black:
        alerts.append({
            "level": "HIGH",
            "code": "RB_PRESENT",
            "message": "存在红/黑灯信号，需立即响应",
        })
    if has_constraint:
        alerts.append({
            "level": "CRITICAL",
            "code": "CONSTRAINT_CEILING",
            "message": "约束圈黑灯触发封顶原则，综合健康度封顶为黑灯",
        })
    if not alerts:
        alerts.append({
            "level": "INFO",
            "code": "NO_RISK",
            "message": "当前无红黑灯风险",
        })
    sec7_status = "critical" if any(a["level"] in ("HIGH", "CRITICAL") for a in alerts) else "ok"
    sec7 = {
        "status": sec7_status,
        "data": {
            "alert_count": len(alerts),
            "items": alerts,
        },
    }

    # ===== §8 沉淀索引（审计轨迹） =====
    audit_view = [
        {
            "id": a.get("id"),
            "event_type": a.get("event_type"),
            "occurred_at": a.get("occurred_at"),
            "actor": a.get("actor"),
            "action": a.get("action"),
        }
        for a in audit_recent
    ]
    sec8_status = "ok" if audit_view else "empty"
    sec8 = {
        "status": sec8_status,
        "data": {
            "audit_recent": audit_view,
        },
    }

    return {
        "case_id": case_id,
        "subject_id": subject_id,
        "period": period,
        "generated_at": datetime.now().isoformat(),
        "sections": {
            "data_collection": sec1,
            "rule_hits": sec2,
            "cross_domain": sec3,
            "root_cause": sec4,
            "historical_compare": sec5,
            "improvement_suggest": sec6,
            "risk_alert": sec7,
            "audit_index": sec8,
        },
    }





__all__ = ["router"]
