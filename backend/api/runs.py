"""诊断运行 API - 发起 / 进度查询 / 重试

架构师方案 11.2：诊断运行发起 + 进度查询 + 重试
- POST /diagnostic-runs 发起运行（支持 idempotency_key 幂等）
- GET  /diagnostic-runs/{run_id} 查询运行进度 + 关联 signal/case 计数
- POST /diagnostic-runs/{run_id}:retry 重试 FAILED 运行
- GET  /subjects/{subject_id}/signals 查询对象多项目/多域信号
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from loguru import logger
from pymysql.err import IntegrityError

from agents import run_diagnostic
from models.database import db_conn
from models.schemas import DiagnosticRunCreate
from services.audit_service import AuditEventType, log_audit
from services.event_bus import publish_event
from services.rule_engine import verify_run_replay
from services.iam import Permission, require_permission
from utils.jwt_auth import UserContext, current_user

router = APIRouter()


# ============================================================
# 端点
# ============================================================

@router.get("/diagnostic-runs", summary="查询诊断运行列表")
async def list_diagnostic_runs(
    status_filter: Optional[str] = None,
    project_version_id: Optional[str] = None,
    page: int = 1,
    size: int = 50,
    user: UserContext = Depends(current_user),
):
    """查询诊断运行列表（支持 status / project_version_id 过滤）

    返回每个 run 的基础信息 + signal/case 计数。
    """
    where = " WHERE 1=1"
    params = []
    if status_filter:
        where += " AND r.status = ?"
        params.append(status_filter)
    if project_version_id:
        where += " AND r.project_version_id = ?"
        params.append(project_version_id)

    size = max(1, min(size, 200))
    page = max(1, page)
    with db_conn() as conn:
        total = conn.execute("SELECT COUNT(*) AS n FROM diagnostic_run r" + where, params).fetchone()["n"]
        rows = conn.execute(
            """SELECT r.*,
                  (SELECT COUNT(*) FROM diagnostic_signal s WHERE s.run_id = r.id) AS signal_count,
                  (SELECT COUNT(*) FROM diagnostic_case c WHERE c.run_id = r.id) AS case_count
               FROM diagnostic_run r""" + where + " ORDER BY r.started_at DESC, r.id DESC LIMIT ? OFFSET ?",
            (*params, size, (page - 1) * size),
        ).fetchall()
    for row in rows:
        row.pop("idempotency_key", None)
    return {"items": rows, "total": total, "page": page, "size": size}


@router.post("/diagnostic-runs", summary="发起诊断运行")
async def create_diagnostic_run(
    req: DiagnosticRunCreate,
    user: UserContext = Depends(require_permission(Permission.RUN_START)),
):
    run_id = f"run_{uuid.uuid4().hex[:12]}"
    try:
        with db_conn() as conn:
            _validate_run_request(conn, req)
            conn.execute(
                """
                INSERT INTO diagnostic_run
                (id, project_version_id, period, scope_id, status, started_at, progress,
                 requested_by, idempotency_key)
                VALUES (?, ?, ?, ?, 'RUNNING', ?, 0, ?, ?)
                """,
                (run_id, req.project_version_id, req.period, req.scope_id,
                 datetime.now().isoformat(), user.user_id, req.idempotency_key.encode() if req.idempotency_key else None),
            )
    except IntegrityError as exc:
        if exc.args[0] != 1062 or not req.idempotency_key:
            raise
        with db_conn() as conn:
            existing = conn.execute(
                """
                SELECT id, status, project_version_id, period, scope_id
                FROM diagnostic_run WHERE requested_by = ? AND idempotency_key = ?
                """,
                (user.user_id, req.idempotency_key.encode()),
            ).fetchone()
        if not existing:
            raise
        if (existing["project_version_id"], existing["period"], existing["scope_id"]) != (
            req.project_version_id, req.period, req.scope_id,
        ):
            raise HTTPException(status_code=409, detail="此提交键已用于不同的诊断参数")
        return {"run_id": existing["id"], "status": existing["status"],
                "project_version_id": existing["project_version_id"], "period": existing["period"]}

    # 写审计
    try:
        log_audit(
            event_type=AuditEventType.RUN_STARTED,
            actor=user.user_id,
            action="start_run",
            target_type="diagnostic_run",
            target_id=run_id,
            trace_id=run_id,
        )
    except Exception as e:
        logger.warning(f"写审计失败: {e}")

    # 发布事件
    try:
        publish_event(
            "DiagnosticRunStarted",
            producer="runs_api",
            subject_ref=run_id,
            trace_id=run_id,
            summary={
                "run_id": run_id,
                "project_version_id": req.project_version_id,
                "period": req.period,
            },
        )
    except Exception as e:
        logger.warning(f"发布 DiagnosticRunStarted 事件失败: {e}")

    final_status = await _execute_run(run_id, req.project_version_id, req.period, req.scope_id, user.user_id)
    return {"run_id": run_id, "status": final_status,
            "project_version_id": req.project_version_id, "period": req.period}


def _validate_run_request(conn, req: DiagnosticRunCreate) -> None:
    if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2]|Q[1-4])", req.period):
        raise HTTPException(status_code=422, detail="诊断周期须为 YYYY-MM 或 YYYY-Q1 至 YYYY-Q4")
    if not conn.execute("SELECT id FROM project_version WHERE id = ?", (req.project_version_id,)).fetchone():
        raise HTTPException(status_code=404, detail="项目版本不存在")
    if req.scope_id is not None:
        row = conn.execute(
            "SELECT id FROM subject_scope WHERE id = ? AND project_version_id = ?",
            (req.scope_id, req.project_version_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=422, detail="范围不属于所选项目版本")


async def _execute_run(run_id: str, version_id: str, period: str, scope_id: Optional[str], user_id: str) -> str:
    error = None
    reason = None
    try:
        result = await run_diagnostic(
            run_id=run_id, project_version_id=version_id, period=period,
            scope={"scope_id": scope_id} if scope_id else {},
            user_id=user_id, trace_id=run_id,
        )
        if result.get("errors"):
            error = "；".join(result["errors"])
        reason = result.get("outputs", {}).get("reason")
    except Exception as exc:
        logger.exception(f"诊断运行 {run_id} 失败")
        error = str(exc) or type(exc).__name__

    final_status = "FAILED" if error else "COMPLETED"
    with db_conn() as conn:
        conn.execute(
            """UPDATE diagnostic_run SET status = ?, completed_at = ?, progress = ?,
               error_msg = ?, result_reason = ? WHERE id = ?""",
            (final_status, datetime.now().isoformat(), 0 if error else 100, error, reason, run_id),
        )
    if error:
        try:
            publish_event("DiagnosticRunFailed", producer="runs_api", subject_ref=run_id,
                          trace_id=run_id, summary={"run_id": run_id, "error": error})
        except Exception:
            logger.exception(f"发布诊断失败事件失败 run={run_id}")
    return final_status


@router.get("/diagnostic-runs/{run_id}", summary="查询诊断运行进度")
async def get_diagnostic_run(
    run_id: str,
    user: UserContext = Depends(current_user),
):
    """查询运行进度，含关联 signal/case 计数"""
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM diagnostic_run WHERE id = ?", (run_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="诊断运行不存在")
        run = dict(row)

        cur = conn.execute(
            "SELECT COUNT(*) AS cnt FROM diagnostic_signal WHERE run_id = ?",
            (run_id,),
        )
        signal_count = cur.fetchone()["cnt"]

        cur = conn.execute(
            "SELECT COUNT(*) AS cnt FROM diagnostic_case WHERE run_id = ?",
            (run_id,),
        )
        case_count = cur.fetchone()["cnt"]

    run.pop("idempotency_key", None)
    run["signal_count"] = signal_count
    run["case_count"] = case_count
    return run


@router.get("/diagnostic-runs/{run_id}/replay", summary="校验诊断运行的冻结输入复算结果")
def verify_diagnostic_run_replay(
    run_id: str,
    user: UserContext = Depends(require_permission(Permission.RULE_SIMULATE)),
):
    report = verify_run_replay(run_id)
    if report is None:
        raise HTTPException(status_code=404, detail="诊断运行不存在")
    return report


@router.post("/diagnostic-runs/{run_id}:retry", summary="重试失败的诊断运行")
async def retry_diagnostic_run(
    run_id: str,
    user: UserContext = Depends(require_permission(Permission.RUN_RETRY)),
):
    """重试一个 FAILED 状态的诊断运行（创建新 run）"""
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM diagnostic_run WHERE id = ?", (run_id,))
        original = cur.fetchone()
        if not original:
            raise HTTPException(status_code=404, detail="诊断运行不存在")
        if original["status"] != "FAILED":
            raise HTTPException(
                status_code=400,
                detail=f"仅 FAILED 状态可重试，当前状态: {original['status']}",
            )

        _validate_run_request(conn, DiagnosticRunCreate(
            project_version_id=original["project_version_id"], period=original["period"],
            scope_id=original["scope_id"],
        ))
        new_run_id = f"run_{uuid.uuid4().hex[:12]}"
        conn.execute(
            """
            INSERT INTO diagnostic_run
            (id, project_version_id, period, scope_id, status, started_at, progress, original_run_id, requested_by)
            VALUES (?, ?, ?, ?, 'RUNNING', ?, 0, ?, ?)
            """,
            (new_run_id, original["project_version_id"], original["period"], original["scope_id"],
             datetime.now().isoformat(), run_id, user.user_id),
        )

    # 写审计
    try:
        log_audit(
            event_type=AuditEventType.RUN_RETRIED,
            actor=user.user_id,
            action="retry_run",
            target_type="diagnostic_run",
            target_id=new_run_id,
            metadata={"original_run_id": run_id},
        )
    except Exception as e:
        logger.warning(f"写审计失败: {e}")

    final_status = await _execute_run(
        new_run_id, original["project_version_id"], original["period"], original["scope_id"], user.user_id,
    )
    return {"run_id": new_run_id, "original_run_id": run_id, "status": final_status}


@router.get("/subjects/{subject_id}/signals", summary="查询对象的多项目/多域信号")
async def list_subject_signals(
    subject_id: str,
    period: Optional[str] = None,
    domain: Optional[str] = None,
    project_id: Optional[str] = None,
    page: int = 1,
    size: int = 50,
    user: UserContext = Depends(current_user),
):
    """查询某对象跨运行/跨域的信号列表

    ABAC 在 cases 层做，此处仅按 current_user 鉴权。
    """
    sql = (
        "SELECT s.* FROM diagnostic_signal s "
        "JOIN diagnostic_run r ON s.run_id = r.id "
        "WHERE s.subject_id = ?"
    )
    params: list = [subject_id]
    if period:
        sql += " AND r.period = ?"
        params.append(period)
    if domain:
        sql += " AND s.domain = ?"
        params.append(domain)
    if project_id:
        sql += " AND r.project_version_id IN (SELECT id FROM project_version WHERE project_id = ?)"
        params.append(project_id)
    sql += " ORDER BY s.created_at DESC"
    with db_conn() as conn:
        cur = conn.execute(sql, params)
        rows = [dict(r) for r in cur.fetchall()]
    size = max(1, min(size, 200))
    page = max(1, page)
    start = (page - 1) * size
    paged = rows[start:start + size]
    return {"items": paged, "total": len(rows), "page": page, "size": size}


__all__ = ["router"]
