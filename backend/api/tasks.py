"""任务与待办 API

- GET /tasks/my-todos  我的待办（按当前用户过滤）
- GET /tasks/stats     任务统计
"""
from __future__ import annotations

import json
from typing import Any, Optional

from fastapi import APIRouter, Depends
from loguru import logger

from models.database import db_conn
from services.task_service import list_tasks_by_assignee, task_stats
from utils.jwt_auth import UserContext, current_user

router = APIRouter()


@router.get("/tasks/my-todos", summary="我的待办")
async def my_todos(
    status_filter: Optional[str] = "PENDING",
    action: Optional[str] = None,
    page: int = 1,
    size: int = 50,
    user: UserContext = Depends(current_user),
):
    """我的待办：按当前用户 user_id 过滤

    返回当前用户需要处理的所有待办任务，包含工作流信息。
    """
    tasks = list_tasks_by_assignee(user.user_id, status=status_filter, limit=1000)

    # 过滤 action
    if action:
        tasks = [t for t in tasks if t.get("action") == action]

    # 补充工作流状态信息
    enriched: list[dict[str, Any]] = []
    for t in tasks:
        wf_state = None
        wf_escalated = False
        if t.get("workflow_id"):
            with db_conn() as conn:
                cur = conn.execute(
                    "SELECT state, escalated FROM workflow_instance WHERE id = ?",
                    (t["workflow_id"],),
                )
                row = cur.fetchone()
                if row:
                    wf_state = row["state"]
                    wf_escalated = bool(row["escalated"])

        # 解析 payload
        payload = t.get("payload")
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except Exception:
                payload = {}

        enriched.append({
            **t,
            "payload": payload,
            "workflow_state": wf_state,
            "workflow_escalated": wf_escalated,
        })

    size = max(1, min(size, 200))
    page = max(1, page)
    start = (page - 1) * size
    paged = enriched[start:start + size]
    return {"items": paged, "total": len(enriched), "page": page, "size": size}


@router.get("/tasks/stats", summary="任务统计")
async def stats(user: UserContext = Depends(current_user)):
    """任务统计概览"""
    return task_stats()


__all__ = ["router"]
