"""指标 API - 指标定义 / 血缘 / 快照查询

架构师方案 11.1：GET /metrics/{id}/lineage 查询指标口径与血缘
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from loguru import logger

from models.database import db_conn
from services.iam import Permission, require_permission
from utils.jwt_auth import UserContext, current_user

router = APIRouter()


@router.get("", summary="查询指标定义列表")
async def list_metrics(
    domain: Optional[str] = None,
    page: int = 1,
    size: int = 50,
    user: UserContext = Depends(current_user),
):
    """查询指标定义列表"""
    with db_conn() as conn:
        if domain:
            cur = conn.execute("SELECT * FROM metric_definition WHERE domain = ?", (domain,))
        else:
            cur = conn.execute("SELECT * FROM metric_definition")
        rows = [dict(row) for row in cur.fetchall()]
    size = max(1, min(size, 200))
    page = max(1, page)
    start = (page - 1) * size
    paged = rows[start:start + size]
    return {"items": paged, "total": len(rows), "page": page, "size": size}


@router.get("/{metric_id}", summary="查询指标定义详情")
async def get_metric(metric_id: str, user: UserContext = Depends(current_user)):
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM metric_definition WHERE id = ?", (metric_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="指标不存在")
        return dict(row)


@router.get("/{metric_id}/lineage", summary="查询指标口径与血缘")
async def get_metric_lineage(metric_id: str, user: UserContext = Depends(current_user)):
    """查询指标血缘（公式 / 源批次 / 转换链）"""
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM metric_definition WHERE id = ?", (metric_id,))
        metric = cur.fetchone()
        if not metric:
            raise HTTPException(status_code=404, detail="指标不存在")
        # 查询相关快照
        cur = conn.execute(
            "SELECT * FROM metric_snapshot WHERE metric_id = ? ORDER BY created_at DESC LIMIT 10",
            (metric_id,),
        )
        snapshots = [dict(row) for row in cur.fetchall()]

    return {
        "metric_id": metric_id,
        "expression": metric["expression"],
        "grain": metric["grain"],
        "unit": metric["unit"],
        "version": metric["version"],
        "snapshots": snapshots,
    }


@router.get("/subjects/{subject_id}/snapshots", summary="查询对象指标快照")
async def get_subject_snapshots(
    subject_id: str,
    period: str | None = Query(None),
    metric_id: str | None = Query(None),
    user: UserContext = Depends(current_user),
):
    """查询某对象的指标快照列表"""
    with db_conn() as conn:
        sql = "SELECT * FROM metric_snapshot WHERE subject_id = ?"
        params: list = [subject_id]
        if period:
            sql += " AND period = ?"
            params.append(period)
        if metric_id:
            sql += " AND metric_id = ?"
            params.append(metric_id)
        sql += " ORDER BY created_at DESC LIMIT 100"
        cur = conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]


__all__ = ["router"]
