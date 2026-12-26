"""业务事件消费者（C2 阶段 2026-07-25 招待费聚焦）

实现以下 consumers：
1. AuditEventConsumer - 所有工作流事件同步写 audit_event
2. ApprovalNotificationConsumer - 审批提交时通知审批人
3. SlaWatcherConsumer - 任务即将到期时催办
4. WorkflowStatsConsumer - 工作流统计计数

消费者注册到事件总线后，会在 publish 时被同步调用。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from typing import Any

from loguru import logger

from models.database import db_conn
from services.event_bus import BusinessEvent, EventType, get_event_bus


# ============================================================
# 消费者 1：审计同步（统一所有工作流事件到 audit_event）
# ============================================================

class AuditEventConsumer:
    """把业务事件同步写入 audit_event 表（轻量版，无 HMAC）"""

    def __init__(self) -> None:
        self.bus = get_event_bus()
        self._subscribed: list[tuple[str, Any]] = []

    def start(self) -> None:
        """订阅关心的事件"""
        for evt in [
            EventType.WORKFLOW_TRANSITION,
            EventType.WORKFLOW_APPROVAL_SUBMITTED,
            EventType.WORKFLOW_APPROVED,
            EventType.WORKFLOW_REJECTED,
            EventType.WORKFLOW_ESCALATED,
            EventType.WORKFLOW_CLOSED,
        ]:
            self.bus.subscribe(evt, self.handle)
            self._subscribed.append((evt, self.handle))
        logger.info(f"AuditEventConsumer 已订阅 {len(self._subscribed)} 个事件")

    def stop(self) -> None:
        for evt, handler in self._subscribed:
            self.bus.unsubscribe(evt, handler)
        self._subscribed.clear()

    def handle(self, event: BusinessEvent) -> None:
        """处理事件 → 写 audit_event"""
        try:
            event_id = f"ae_{uuid.uuid4().hex[:16]}"
            with db_conn() as conn:
                conn.execute(
                    """
                    INSERT INTO audit_event (id, actor, action, resource, resource_id, purpose, occurred_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event_id,
                        event.actor or "system",
                        event.event_type.upper().split(".")[-1],
                        "workflow",
                        event.workflow_id,
                        f"{event.from_state}→{event.to_state}; reason={event.reason or ''}",
                        event.occurred_at,
                    ),
                )
            logger.debug(f"审计写入: {event.event_type} workflow={event.workflow_id}")
        except Exception as e:
            logger.error(f"审计写入失败: {e}")


# ============================================================
# 消费者 2：审批通知（提交审批时通知审批人）
# ============================================================

class ApprovalNotificationConsumer:
    """审批提交事件 → 创建应用内通知（写入 task / log）"""

    def __init__(self) -> None:
        self.bus = get_event_bus()
        self._subscribed: list[tuple[str, Any]] = []

    def start(self) -> None:
        for evt in [EventType.WORKFLOW_APPROVAL_SUBMITTED, EventType.WORKFLOW_ESCALATED]:
            self.bus.subscribe(evt, self.handle)
            self._subscribed.append((evt, self.handle))
        logger.info(f"ApprovalNotificationConsumer 已订阅 {len(self._subscribed)} 个事件")

    def stop(self) -> None:
        for evt, handler in self._subscribed:
            self.bus.unsubscribe(evt, handler)
        self._subscribed.clear()

    def handle(self, event: BusinessEvent) -> None:
        """处理：记录通知日志（MVP 不实现完整通知中心，写入 audit）"""
        try:
            logger.info(
                f"[通知] 审批事件: workflow={event.workflow_id} "
                f"actor={event.actor} type={event.event_type} "
                f"task={event.task_id}"
            )
        except Exception as e:
            logger.error(f"通知处理失败: {e}")


# ============================================================
# 消费者 3：SLA 监控（催办）
# ============================================================

class SlaWatcherConsumer:
    """SLA 监控：定期检查超时任务，发催办事件

    调用方式：
        watcher = SlaWatcherConsumer()
        watcher.start()  # 启动后台线程
        watcher.stop()   # 停止
    """

    def __init__(self, scan_interval_seconds: int = 60) -> None:
        self.bus = get_event_bus()
        self._subscribed: list[tuple[str, Any]] = []
        self.scan_interval = scan_interval_seconds
        self._stop_event = __import__("threading").Event()
        self._thread: Optional[Any] = None

    def start(self) -> None:
        """订阅事件 + 启动后台扫描线程"""
        import threading
        self.bus.subscribe(EventType.TASK_CREATED, self.handle_task_created)
        self._subscribed.append((EventType.TASK_CREATED, self.handle_task_created))
        self._thread = threading.Thread(target=self._scan_loop, daemon=True, name="SlaWatcherConsumer")
        self._thread.start()
        logger.info(f"SlaWatcherConsumer 已启动（扫描间隔 {self.scan_interval}s）")

    def stop(self) -> None:
        for evt, handler in self._subscribed:
            self.bus.unsubscribe(evt, handler)
        self._subscribed.clear()
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)

    def handle_task_created(self, event: BusinessEvent) -> None:
        """任务创建事件：记录日志"""
        logger.debug(f"SLA watcher 记录新任务: {event.task_id}")

    def _scan_loop(self) -> None:
        """后台线程：定期扫描超时任务，发催办事件"""
        import time
        while not self._stop_event.is_set():
            try:
                self._scan_once()
            except Exception as e:
                logger.error(f"SLA 扫描异常: {e}")
            self._stop_event.wait(self.scan_interval)

    def _scan_once(self) -> None:
        """单次扫描：找出超时任务，发布 TASK_OVERDUE 事件"""
        from services.event_bus import make_event
        now = datetime.now().isoformat()
        with db_conn() as conn:
            cur = conn.execute(
                """
                SELECT id, workflow_id, case_id, action, due_at
                FROM task
                WHERE status = 'PENDING' AND due_at IS NOT NULL AND due_at < ?
                LIMIT 50
                """,
                (now,),
            )
            overdue = [dict(r) for r in cur.fetchall()]
        for t in overdue:
            event = make_event(
                EventType.TASK_OVERDUE,
                workflow_id=t["workflow_id"],
                case_id=t["case_id"],
                task_id=t["id"],
                reason=f"任务超时 due_at={t['due_at']}",
                metadata={"action": t["action"]},
            )
            self.bus.publish(event)
        if overdue:
            logger.warning(f"SLA 扫描: 发现 {len(overdue)} 个超时任务")


# ============================================================
# 消费者 4：工作流统计
# ============================================================

class WorkflowStatsConsumer:
    """工作流统计：按状态计数，发布到 memory/metrics（MVP 简化为日志）"""

    def __init__(self) -> None:
        self.bus = get_event_bus()
        self._subscribed: list[tuple[str, Any]] = []
        self.state_counts: dict[str, int] = {}

    def start(self) -> None:
        self.bus.subscribe(EventType.WORKFLOW_TRANSITION, self.handle)
        self._subscribed.append((EventType.WORKFLOW_TRANSITION, self.handle))
        logger.info("WorkflowStatsConsumer 已订阅 workflow.transition")

    def stop(self) -> None:
        for evt, handler in self._subscribed:
            self.bus.unsubscribe(evt, handler)
        self._subscribed.clear()

    def handle(self, event: BusinessEvent) -> None:
        to_state = event.to_state
        if to_state:
            self.state_counts[to_state] = self.state_counts.get(to_state, 0) + 1
        logger.debug(f"统计: {event.to_state} → 累计 {self.state_counts.get(to_state, 0)}")

    def get_counts(self) -> dict[str, int]:
        return dict(self.state_counts)


# ============================================================
# 注册便捷入口
# ============================================================

def register_default_consumers() -> dict[str, Any]:
    """注册并启动默认 consumers

    Returns:
        dict with started consumer instances
    """
    audit = AuditEventConsumer()
    audit.start()
    notifier = ApprovalNotificationConsumer()
    notifier.start()
    sla = SlaWatcherConsumer()
    sla.start()
    stats = WorkflowStatsConsumer()
    stats.start()
    return {
        "audit": audit,
        "notifier": notifier,
        "sla": sla,
        "stats": stats,
    }


__all__ = [
    "AuditEventConsumer",
    "ApprovalNotificationConsumer",
    "SlaWatcherConsumer",
    "WorkflowStatsConsumer",
    "register_default_consumers",
]
