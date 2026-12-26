"""业务事件总线 - in-process 发布/订阅（C2 阶段 2026-07-25 招待费聚焦）

设计目标：
- 解耦工作流引擎与下游副作用（通知 / 催办 / 统计 / 审计）
- 支持同步事件分发（业务事件触发即处理；MVP 不引入消息队列）
- 支持多订阅者 fan-out
- 异常隔离：单个 consumer 异常不影响其他 consumer

事件类型：
- workflow.transition：工作流状态转换
- workflow.approval_submitted：提交审批
- workflow.approved：审批通过
- workflow.rejected：审批打回
- workflow.escalated：工作流升级
- workflow.closed：工作流闭环
- task.created：任务创建
- task.due_soon：任务即将到期（催办）

事件载荷：
- 全部带 workflow_id、case_id、actor、occurred_at
- 附带 from_state / to_state / reason 等
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Optional

from loguru import logger

from models.database import db_conn


# ============================================================
# 事件类型常量
# ============================================================

class EventType:
    WORKFLOW_TRANSITION = "workflow.transition"
    WORKFLOW_APPROVAL_SUBMITTED = "workflow.approval_submitted"
    WORKFLOW_APPROVED = "workflow.approved"
    WORKFLOW_REJECTED = "workflow.rejected"
    WORKFLOW_ESCALATED = "workflow.escalated"
    WORKFLOW_CLOSED = "workflow.closed"
    TASK_CREATED = "task.created"
    TASK_DUE_SOON = "task.due_soon"
    TASK_OVERDUE = "task.overdue"


# ============================================================
# 事件数据
# ============================================================

@dataclass
class BusinessEvent:
    """业务事件"""
    event_id: str
    event_type: str
    occurred_at: str
    producer: Optional[str] = None
    subject_ref: Optional[str] = None
    summary: dict[str, Any] = field(default_factory=dict)
    workflow_id: Optional[str] = None
    case_id: Optional[str] = None
    actor: Optional[str] = None
    from_state: Optional[str] = None
    to_state: Optional[str] = None
    task_id: Optional[str] = None
    reason: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        # 输出 camelCase 字段，与 SSE 前端约定一致（eventType / subjectRef / summary）
        return {
            "event_id": self.event_id,
            "eventType": self.event_type,
            "occurredAt": self.occurred_at,
            "producer": self.producer,
            "subjectRef": self.subject_ref,
            "summary": self.summary,
            "workflowId": self.workflow_id,
            "caseId": self.case_id,
            "actor": self.actor,
            "fromState": self.from_state,
            "toState": self.to_state,
            "taskId": self.task_id,
            "reason": self.reason,
            "metadata": self.metadata,
        }


# ============================================================
# 事件总线
# ============================================================

class EventBus:
    """in-process 业务事件总线

    用法：
    - bus = get_event_bus()
    - bus.subscribe(EventType.WORKFLOW_TRANSITION, my_handler)
    - bus.publish(BusinessEvent(...))

    消费者异常隔离：单个 consumer 异常被捕获并日志，不影响其他 consumer。
    """

    def __init__(self) -> None:
        self._subscribers: dict[str, list[Callable[[BusinessEvent], None]]] = {}
        self._async_subscribers: dict[str, list[Callable[[BusinessEvent], Any]]] = {}
        self._lock = threading.Lock()
        self._stats = {
            "published": 0,
            "delivered": 0,
            "errors": 0,
            "by_type": {},
        }
        # 最近事件环形缓冲，供 SSE 历史回放（上限 200）
        self._history: deque[dict[str, Any]] = deque(maxlen=200)

    def subscribe(self, event_type: str, handler: Callable[[BusinessEvent], None]) -> None:
        """订阅事件（同步消费者）"""
        with self._lock:
            self._subscribers.setdefault(event_type, []).append(handler)
        logger.debug(f"事件订阅: {event_type} -> {handler.__name__}")

    def subscribe_async(self, event_type: str, handler: Callable[[BusinessEvent], Any]) -> None:
        """订阅事件（异步消费者，用于 SSE 流式推送）"""
        with self._lock:
            self._async_subscribers.setdefault(event_type, []).append(handler)
        logger.debug(f"异步事件订阅: {event_type} -> {getattr(handler, '__name__', '?')}")

    def unsubscribe(self, event_type: str, handler: Callable[[BusinessEvent], None]) -> None:
        """退订事件（同时兜底移除异步订阅者，SSE 关闭安全）"""
        with self._lock:
            subs = self._subscribers.get(event_type, [])
            if handler in subs:
                subs.remove(handler)
                logger.debug(f"事件退订: {event_type} -> {getattr(handler, '__name__', '?')}")
            async_subs = self._async_subscribers.get(event_type, [])
            if handler in async_subs:
                async_subs.remove(handler)

    def unsubscribe_async(self, event_type: str, handler: Callable[[BusinessEvent], Any]) -> None:
        """退订异步事件"""
        with self._lock:
            subs = self._async_subscribers.get(event_type, [])
            if handler in subs:
                subs.remove(handler)

    def recent_events(self, limit: int = 50) -> list[dict[str, Any]]:
        """返回最近若干条事件（旧 -> 新），供 SSE 历史回放。"""
        with self._lock:
            items = list(self._history)
        return items[-limit:] if limit > 0 else items

    async def _safe_async(self, handler: Callable[[BusinessEvent], Any], event: BusinessEvent) -> None:
        """异常隔离地执行单个异步消费者。"""
        try:
            await handler(event)
            with self._lock:
                self._stats["delivered"] += 1
        except Exception as e:
            with self._lock:
                self._stats["errors"] += 1
            logger.error(f"事件 async consumer 异常 {event.event_type} -> {getattr(handler, '__name__', '?')}: {e}")

    def _dispatch_async(self, event: BusinessEvent) -> None:
        """将事件调度给异步订阅者（在当前事件循环线程执行）。"""
        with self._lock:
            handlers = list(self._async_subscribers.get("*", [])) + list(self._async_subscribers.get(event.event_type, []))
        if not handlers:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            # 当前没有运行中的事件循环（纯同步上下文），无法调度异步订阅者
            logger.warning("EventBus: 无运行中的事件循环，跳过异步订阅者分发")
            return
        for handler in handlers:
            try:
                asyncio.run_coroutine_threadsafe(self._safe_async(handler, event), loop)
            except Exception as e:
                logger.error(f"EventBus: 调度异步订阅者失败: {e}")

    def publish(self, event: BusinessEvent) -> None:
        """发布事件（同步 fan-out + 异步调度 + 历史记录）"""
        with self._lock:
            self._stats["published"] += 1
            self._stats["by_type"][event.event_type] = self._stats["by_type"].get(event.event_type, 0) + 1
            self._history.append(event.to_dict())

        handlers = list(self._subscribers.get(event.event_type, []))
        if handlers:
            for handler in handlers:
                try:
                    handler(event)
                    with self._lock:
                        self._stats["delivered"] += 1
                except Exception as e:
                    with self._lock:
                        self._stats["errors"] += 1
                    logger.error(f"事件 consumer 异常 {event.event_type} -> {handler.__name__}: {e}")
        else:
            logger.debug(f"事件 {event.event_type} 无同步订阅者")

        # 异步订阅者（SSE），与主流程解耦
        self._dispatch_async(event)

    def stats(self) -> dict[str, Any]:
        """获取事件总线统计"""
        return dict(self._stats)


# ============================================================
# 全局单例
# ============================================================

_BUS: Optional[EventBus] = None
_BUS_LOCK = threading.Lock()


def get_event_bus() -> EventBus:
    """获取全局事件总线单例"""
    global _BUS
    with _BUS_LOCK:
        if _BUS is None:
            _BUS = EventBus()
        return _BUS


def reset_event_bus() -> None:
    """重置事件总线（仅用于测试）"""
    global _BUS
    with _BUS_LOCK:
        _BUS = None


# ============================================================
# 便利函数
# ============================================================

def make_event(
    event_type: str,
    *,
    workflow_id: Optional[str] = None,
    case_id: Optional[str] = None,
    actor: Optional[str] = None,
    from_state: Optional[str] = None,
    to_state: Optional[str] = None,
    task_id: Optional[str] = None,
    reason: Optional[str] = None,
    producer: Optional[str] = None,
    subject_ref: Optional[str] = None,
    summary: Optional[dict[str, Any]] = None,
    metadata: Optional[dict[str, Any]] = None,
) -> BusinessEvent:
    """构造一个 BusinessEvent，自动填 id + occurred_at"""
    return BusinessEvent(
        event_id=f"evt_{uuid.uuid4().hex[:16]}",
        event_type=event_type,
        occurred_at=datetime.now().isoformat(),
        producer=producer,
        subject_ref=subject_ref,
        summary=summary or {},
        workflow_id=workflow_id,
        case_id=case_id,
        actor=actor,
        from_state=from_state,
        to_state=to_state,
        task_id=task_id,
        reason=reason,
        metadata=metadata or {},
    )


def publish_event(
    event_type: str,
    *,
    workflow_id: Optional[str] = None,
    case_id: Optional[str] = None,
    actor: Optional[str] = None,
    from_state: Optional[str] = None,
    to_state: Optional[str] = None,
    task_id: Optional[str] = None,
    reason: Optional[str] = None,
    producer: Optional[str] = None,
    subject_ref: Optional[str] = None,
    summary: Optional[dict[str, Any]] = None,
    metadata: Optional[dict[str, Any]] = None,
) -> str:
    """发布业务事件（一站式 helper）

    注意：subject_ref / summary 由 SSE 流式推送用于事件过滤，
    必须随事件一起携带，否则前端 stream 无法匹配到对应 run/case。
    """
    event = make_event(
        event_type,
        workflow_id=workflow_id,
        case_id=case_id,
        actor=actor,
        from_state=from_state,
        to_state=to_state,
        task_id=task_id,
        reason=reason,
        producer=producer,
        subject_ref=subject_ref,
        summary=summary,
        metadata=metadata,
    )
    get_event_bus().publish(event)
    return event.event_id


__all__ = [
    "BusinessEvent",
    "EventBus",
    "EventType",
    "get_event_bus",
    "reset_event_bus",
    "make_event",
    "publish_event",
]
