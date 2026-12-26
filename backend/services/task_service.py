"""任务服务 - 待办 / 通知 / 催办 / 升级

架构师方案：
- 任务合并：相同 (workflow_id, action, stage_order) 的待办自动合并，避免任务过载
- 通知通道：应用内通知为主（MVP 内置）
- 催办：超时自动催办
- 升级：黑灯 48h / 红灯 7 天

任务动作类型：
- APPROVE_PLAN 审批改进计划
- SUBMIT_FEEDBACK 提交反馈
- SUBMIT_APPEAL 提交申诉
- REVIEW_CASE 复核诊断卡
- ESCALATION_REVIEW 升级审查
- DATA_REMEDIATION 数据补数
"""
from __future__ import annotations

import json
import uuid
from contextlib import nullcontext
from datetime import datetime, timedelta
from typing import Any, Optional

from loguru import logger

from models.database import db_conn



# ============================================================
# 任务创建
# ============================================================

def create_task(
    workflow_id: Optional[str],
    assignee_role: str,
    action: str,
    due_at: Optional[str] = None,
    priority: str = "P1",
    case_id: Optional[str] = None,
    payload: Optional[dict[str, Any]] = None,
    assignee_person_id: Optional[str] = None,
    *,
    connection=None,
) -> str:
    """创建任务（合并待办，避免任务过载）

    注：原 L1 阀门配置表（valve_config）已下线；合并行为改为硬编码默认开启，
    并按 (workflow_id, action, stage_order) 去重，不同审批阶段互不合并。
    """
    task_id = f"task_{uuid.uuid4().hex[:12]}"
    assignee = assignee_person_id or assignee_role

    with (db_conn() if connection is None else nullcontext(connection)) as conn:
        # 任务阀门：默认开启合并（阀门配置表已下线）
        merge_duplicate = True

        if merge_duplicate and workflow_id and action:
            cur = conn.execute("""
                SELECT id, payload, assignee FROM task
                WHERE workflow_id = ? AND action = ? AND status = 'PENDING'
            """, (workflow_id, action))
            new_stage = (payload or {}).get("stage_order")
            for row in cur.fetchall():
                if action == "confirm_card" and row["assignee"] != assignee:
                    continue
                existing_stage = None
                try:
                    existing_stage = json.loads(row["payload"] or "{}").get("stage_order")
                except Exception:
                    pass
                if existing_stage == new_stage:
                    logger.debug(f"任务阀门触发：已存在待办 {row['id']}, 跳过创建")
                    return row["id"]

        conn.execute("""
            INSERT INTO task
            (id, workflow_id, case_id, assignee, action, due_at, status, priority, payload)
            VALUES (?, ?, ?, ?, ?, ?, 'PENDING', ?, ?)
        """, (
            task_id, workflow_id, case_id,
            assignee,
            action, due_at, priority,
            json.dumps(payload or {}, ensure_ascii=False, default=str),
        ))
    return task_id


def get_task(task_id: str) -> Optional[dict[str, Any]]:
    """查询任务"""
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM task WHERE id = ?", (task_id,))
        row = cur.fetchone()
        if not row:
            return None
        result = dict(row)
        if result.get("payload"):
            try:
                result["payload"] = json.loads(result["payload"])
            except Exception:
                pass
        return result


def list_pending_tasks(
    assignee: Optional[str] = None,
    action: Optional[str] = None,
    case_id: Optional[str] = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """查询待办任务"""
    sql = "SELECT * FROM task WHERE status = 'PENDING'"
    params = []
    if assignee:
        sql += " AND assignee = ?"
        params.append(assignee)
    if action:
        sql += " AND action = ?"
        params.append(action)
    if case_id:
        sql += " AND case_id = ?"
        params.append(case_id)
    sql += " ORDER BY due_at ASC LIMIT ?"
    params.append(limit)

    with db_conn() as conn:
        cur = conn.execute(sql, params)
        results = []
        for row in cur.fetchall():
            item = dict(row)
            if item.get("payload"):
                try:
                    item["payload"] = json.loads(item["payload"])
                except Exception:
                    pass
            results.append(item)
    return results


def list_tasks_by_assignee(assignee: str, status: Optional[str] = None,
                            limit: int = 50) -> list[dict[str, Any]]:
    """按受理人查询任务"""
    sql = "SELECT * FROM task WHERE assignee = ?"
    params = [assignee]
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)

    with db_conn() as conn:
        cur = conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]


# ============================================================
# 任务完成
# ============================================================

def complete_task(task_id: str, completer: str, result: str = "DONE",
                  note: Optional[str] = None) -> bool:
    """完成任务"""
    with db_conn() as conn:
        cur = conn.execute("UPDATE task SET status = ?, completed_at = ?, updated_at = ? WHERE id = ? AND status = 'PENDING'",
                          (result, datetime.now().isoformat(), datetime.now().isoformat(), task_id))
        affected = cur.rowcount
        if affected:
            logger.info(f"任务完成: {task_id} by {completer} ({result})")
        return affected > 0


def complete_task_by_workflow(workflow_id: str, completer: str, result: str) -> int:
    """完成工作流下所有 PENDING 任务"""
    with db_conn() as conn:
        cur = conn.execute("""
            UPDATE task SET status = ?, completed_at = ?, updated_at = ?
            WHERE workflow_id = ? AND status = 'PENDING'
        """, (result, datetime.now().isoformat(), datetime.now().isoformat(), workflow_id))
        return cur.rowcount


# ============================================================
# 催办
# ============================================================

def remind_overdue() -> list[dict[str, Any]]:
    """催办所有超时未完成任务"""
    now = datetime.now().isoformat()
    overdue = []
    with db_conn() as conn:
        cur = conn.execute("""
            SELECT * FROM task
            WHERE status = 'PENDING' AND due_at IS NOT NULL AND due_at < ?
        """, (now,))
        for row in cur.fetchall():
            task = dict(row)
            overdue.append(task)
            # 创建催办通知（这里简化为日志，实际可发应用内通知）
            logger.warning(f"任务超时催办: {task['id']} assignee={task['assignee']} due={task['due_at']}")
    return overdue


# ============================================================
# 任务统计
# ============================================================

def task_stats() -> dict[str, Any]:
    """任务统计（用于运营看板）"""
    with db_conn() as conn:
        cur = conn.execute("""
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN status = 'PENDING' THEN 1 ELSE 0 END) as pending,
                SUM(CASE WHEN status = 'DONE' THEN 1 ELSE 0 END) as done,
                SUM(CASE WHEN status = 'PENDING' AND due_at < datetime('now') THEN 1 ELSE 0 END) as overdue
            FROM task
        """)
        row = cur.fetchone()
        if not row:
            return {"total": 0, "pending": 0, "done": 0, "overdue": 0}
        return {
            "total": row["total"] or 0,
            "pending": row["pending"] or 0,
            "done": row["done"] or 0,
            "overdue": row["overdue"] or 0,
        }
