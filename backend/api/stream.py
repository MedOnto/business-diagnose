"""SSE 流式推送 API - 实时事件订阅

架构师方案 11.3：SSE 流式推送
- GET /stream/runs/{run_id}    订阅指定 run 的事件流
- GET /stream/cases/{case_id}  订阅指定 case 的事件流
- GET /stream/events           全局事件流（需 AUDIT_READ 权限或 admin）

实现要点：
- StreamingResponse + async generator
- 先回放最近 50 条历史事件（按 subject_ref/summary 过滤）
- 订阅新事件，30s 心跳保活
"""
from __future__ import annotations

import asyncio
import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from loguru import logger

from services.event_bus import get_event_bus
from services.iam import Permission
from utils.jwt_auth import UserContext, decode_token

router = APIRouter()


# ============================================================
# SSE 鉴权：EventSource 不支持 header，token 通过 query 传递
# ============================================================

async def _sse_user(token: str | None = Query(default=None)) -> UserContext:
    """SSE 端点鉴权依赖：从 query 参数 ?token=xxx 读取 JWT"""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未提供认证凭据",
        )
    return decode_token(token)


async def _sse_admin_user(user: UserContext = Depends(_sse_user)) -> UserContext:
    """SSE admin 鉴权：需 admin 角色或 AUDIT_READ 权限"""
    if not (user.has_permission(Permission.AUDIT_READ) or "admin" in user.roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="需要 AUDIT_READ 权限或 admin 角色",
        )
    return user


# ============================================================
# 过滤匹配
# ============================================================

def _matches_filter(evt: dict[str, Any], ref_id: Optional[str], ref_key: str) -> bool:
    """事件过滤匹配

    - ref_id 为 None 时表示不过滤（全局流）
    - 命中条件：subjectRef == ref_id 或 summary.<ref_key> == ref_id
    """
    if ref_id is None:
        return True
    if evt.get("subjectRef") == ref_id:
        return True
    summary = evt.get("summary") or {}
    if isinstance(summary, dict) and summary.get(ref_key) == ref_id:
        return True
    return False


def _format_sse(evt: dict[str, Any]) -> str:
    """格式化为 SSE 数据帧"""
    return f"event: {evt.get('eventType', 'message')}\ndata: {json.dumps(evt, ensure_ascii=False)}\n\n"


# ============================================================
# 通用事件生成器
# ============================================================

async def _event_generator(
    ref_id: Optional[str],
    ref_key: str,
    history_limit: int = 50,
    keepalive_timeout: int = 30,
):
    """通用 SSE 事件生成器

    - 先回放最近 history_limit 条历史事件（按 ref_id/ref_key 过滤）
    - 订阅新事件，keepalive_timeout 秒无事件则发心跳
    """
    bus = get_event_bus()

    # 1. 回放历史事件
    try:
        for evt in bus.recent_events(limit=history_limit):
            if _matches_filter(evt, ref_id, ref_key):
                yield _format_sse(evt)
    except Exception as e:
        logger.warning(f"SSE 历史事件回放失败: {e}")

    # 2. 订阅新事件
    queue: asyncio.Queue = asyncio.Queue()

    async def handler(event):
        try:
            evt_dict = event.to_dict()
            if _matches_filter(evt_dict, ref_id, ref_key):
                await queue.put(evt_dict)
        except Exception as e:
            logger.warning(f"SSE handler 处理事件失败: {e}")

    bus.subscribe_async("*", handler)
    try:
        while True:
            try:
                evt = await asyncio.wait_for(queue.get(), timeout=keepalive_timeout)
                yield _format_sse(evt)
            except asyncio.TimeoutError:
                # 30s 心跳保活
                yield ": keepalive\n\n"
    finally:
        try:
            bus.unsubscribe("*", handler)
        except Exception:
            pass


# ============================================================
# 端点
# ============================================================

@router.get("/runs/{run_id}", summary="订阅指定 run 的事件流")
async def stream_run_events(
    run_id: str,
    user: UserContext = Depends(_sse_user),
):
    """订阅指定 run 的事件流（subjectRef == run_id 或 summary.run_id == run_id）"""
    return StreamingResponse(
        _event_generator(ref_id=run_id, ref_key="run_id"),
        media_type="text/event-stream",
    )


@router.get("/cases/{case_id}", summary="订阅指定 case 的事件流")
async def stream_case_events(
    case_id: str,
    user: UserContext = Depends(_sse_user),
):
    """订阅指定 case 的事件流（subjectRef == case_id 或 summary.case_id == case_id）"""
    return StreamingResponse(
        _event_generator(ref_id=case_id, ref_key="case_id"),
        media_type="text/event-stream",
    )


@router.get("/events", summary="全局事件流（admin / AUDIT_READ）")
async def stream_all_events(
    user: UserContext = Depends(_sse_admin_user),
):
    """全局事件流（不做过滤，需 AUDIT_READ 权限或 admin 角色）"""
    return StreamingResponse(
        _event_generator(ref_id=None, ref_key=""),
        media_type="text/event-stream",
    )


__all__ = ["router"]
