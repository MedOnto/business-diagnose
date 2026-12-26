"""审计 API - 审计日志查询 + trace 链路 + 统计 + 导出审批

架构师方案 10.3：审计日志 + trace 链路 + 治理台导出审批
- GET  /audit/events                       查询审计事件列表（多维度过滤）
- GET  /audit/events/{event_id}            单条审计事件详情
- GET  /audit/trace/{trace_id}             按 trace_id 查询调用链
- GET  /audit/trace-by-entity              按 target_type/target_id 聚合 trace 链路
- GET  /audit/stats                        审计事件统计（按 event_type 聚合）

注意：未使用 `from __future__ import annotations`，因 pydantic 2.11 + Python 3.13
处理 ForwardRef('Optional[str]') + Query() 时会触发 TypeAdapter 错误。
"""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from loguru import logger
from services.audit_service import (
    audit_stats,
    get_audit_event,
    get_trace,
    list_audit_events,
)
from services.iam import (
    Permission,
    require_permission,
)
from utils.jwt_auth import UserContext

router = APIRouter()


# ============================================================
# 端点 - 审计事件
# ============================================================

@router.get("/audit/events", summary="查询审计事件列表")
async def list_events(
    event_type: str | None = None,
    actor: str | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    trace_id: str | None = None,
    start_at: str | None = None,
    end_at: str | None = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    user: UserContext = Depends(require_permission(Permission.AUDIT_READ)),
):
    """查询审计事件列表，支持 event_type/actor/target_type/target_id/trace_id/时间区间/分页"""
    try:
        return list_audit_events(
            event_type=event_type,
            actor=actor,
            target_type=target_type,
            target_id=target_id,
            trace_id=trace_id,
            start_at=start_at,
            end_at=end_at,
            limit=limit,
            offset=offset,
        )
    except Exception as e:
        logger.exception(f"查询审计事件列表失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"查询审计事件失败: {e}",
        )


@router.get("/audit/events/{event_id}", summary="单条审计事件详情")
async def get_event(
    event_id: str,
    user: UserContext = Depends(require_permission(Permission.AUDIT_READ)),
):
    """获取单条审计事件详情（404 if not found）"""
    try:
        event = get_audit_event(event_id)
    except Exception as e:
        logger.exception(f"查询审计事件 {event_id} 失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"查询审计事件失败: {e}",
        )
    if not event:
        raise HTTPException(status_code=404, detail="审计事件不存在")
    return event


@router.get("/audit/trace/{trace_id}", summary="按 trace_id 查询调用链")
async def get_trace_chain(
    trace_id: str,
    user: UserContext = Depends(require_permission(Permission.AUDIT_READ)),
):
    """按 trace_id 获取完整调用链（同一 trace_id 下的所有审计事件）"""
    try:
        return get_trace(trace_id)
    except Exception as e:
        logger.exception(f"查询 trace {trace_id} 失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"查询调用链失败: {e}",
        )


@router.get("/audit/trace-by-entity", summary="按实体聚合 trace 链路")
async def get_traces_by_entity(
    target_type: str = Query(..., description="实体类型 case/knowledge/pdca/project 等"),
    target_id: str = Query(..., description="实体 ID"),
    limit: int = Query(50, ge=1, le=200),
    user: UserContext = Depends(require_permission(Permission.AUDIT_READ)),
):
    """按 target_type + target_id 聚合该实体上发生过的所有审计事件
    返回:
      - entity: {target_type, target_id}
      - chains: 列表，每个元素是一个完整 trace（含该 trace 的所有事件按时间排序）
      - standalone: 没有 trace_id 的孤立事件列表
      - summary: 统计
    """
    try:
        # 拉所有相关事件
        events = list_audit_events(
            target_type=target_type,
            target_id=target_id,
            limit=limit,
        )
        # 按 trace_id 聚合
        chains_map: dict[str, list[dict[str, Any]]] = {}
        standalone: list[dict[str, Any]] = []
        for ev in events:
            tid = ev.get("trace_id")
            if tid:
                chains_map.setdefault(tid, []).append(ev)
            else:
                standalone.append(ev)
        # 整理为列表（按 trace 最新事件时间倒序）
        chains = []
        for tid, evs in chains_map.items():
            evs_sorted = sorted(evs, key=lambda x: x.get("occurred_at") or "")
            chains.append({
                "trace_id": tid,
                "event_count": len(evs_sorted),
                "first_at": evs_sorted[0].get("occurred_at"),
                "last_at": evs_sorted[-1].get("occurred_at"),
                "event_types": sorted({e.get("event_type") or "" for e in evs_sorted if e.get("event_type")}),
                "events": evs_sorted,
            })
        chains.sort(key=lambda c: c["last_at"] or "", reverse=True)

        # 事件类型分布
        type_count: dict[str, int] = {}
        actor_count: dict[str, int] = {}
        for ev in events:
            t = ev.get("event_type") or "UNKNOWN"
            type_count[t] = type_count.get(t, 0) + 1
            a = ev.get("actor") or "system"
            actor_count[a] = actor_count.get(a, 0) + 1

        return {
            "entity": {"target_type": target_type, "target_id": target_id},
            "summary": {
                "total_events": len(events),
                "trace_count": len(chains),
                "standalone_count": len(standalone),
                "by_type": type_count,
                "by_actor": actor_count,
            },
            "chains": chains,
            "standalone": standalone,
        }
    except Exception as e:
        logger.exception(f"按实体聚合 trace 失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"按实体聚合 trace 失败: {e}",
        )


@router.get("/audit/stats", summary="审计事件统计")
async def get_audit_stats(
    user: UserContext = Depends(require_permission(Permission.AUDIT_READ)),
):
    """审计事件统计：返回 {total, byType: {event_type: count}}"""
    try:
        return audit_stats()
    except Exception as e:
        logger.exception(f"查询审计统计失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"查询审计统计失败: {e}",
        )


# ============================================================

__all__ = ["router"]
