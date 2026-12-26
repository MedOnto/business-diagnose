"""工作协同 / 小龙虾 / 钉钉 stub

对应架构师方案 v1.0_20260717 第 11.1 节企业源系统集成（6）工作协同/小龙虾/钉钉：
- 提供：待办、通知、审批（双向）
- 函数：send_notification / send_todo / create_approval / fetch_approval_status
- 字段：双向通道，触发响应与回执

Mock 实现：仅记录日志返回成功响应，不真正调用钉钉/小龙虾网关。
用于工作流引擎触发待办、申诉审批、通知推送等场景的集成占位。
不调用真实系统，纯内存 Mock，幂等。
"""
from __future__ import annotations

import hashlib
import time
import uuid
from datetime import datetime
from typing import Any, Optional

from loguru import logger


# ============================================================
# 默认主数据
# ============================================================

_CHANNELS: list[str] = ["DINGTALK", "XLB", "EMAIL", "WEBHOOK"]

# 内存中的审批单状态表（用于 fetch_approval_status 回查）
_APPROVAL_STORE: dict[str, dict[str, Any]] = {}


# ============================================================
# 工具函数
# ============================================================

def _now_iso() -> str:
    return datetime.now().isoformat()


def _approval_id() -> str:
    """生成稳定的审批单 id（基于时间戳 + uuid）"""
    return f"APV_{uuid.uuid4().hex[:12]}"


def _status_seed(approval_id: str) -> int:
    """根据 approval_id 生成稳定状态种子"""
    h = hashlib.md5(approval_id.encode("utf-8")).hexdigest()
    return int(h[:8], 16)


# ============================================================
# 主函数
# ============================================================

def send_notification(
    user_id: str,
    message: str,
    channel: str = "DINGTALK",
) -> dict:
    """向指定用户推送通知

    Args:
        user_id: 接收用户 id
        message: 通知内容
        channel: 通道，默认 DINGTALK；可选 XLB / EMAIL / WEBHOOK

    Returns:
        dict，含 ok / message_id / channel / sent_at
    """
    logger.info(
        f"collab_stub.send_notification(user={user_id}, channel={channel}, "
        f"msg_len={len(message)})"
    )
    if channel not in _CHANNELS:
        logger.warning(f"未知通道 {channel}，将按 DINGTALK 处理")
        channel = "DINGTALK"
    return {
        "ok": True,
        "message_id": f"MSG_{uuid.uuid4().hex[:12]}",
        "channel": channel,
        "user_id": user_id,
        "sent_at": _now_iso(),
    }


def send_todo(
    user_id: str,
    task_id: str,
    action_url: str,
    *,
    title: str = "",
    due_at: Optional[str] = None,
) -> dict:
    """向指定用户推送待办

    Args:
        user_id: 接收用户 id
        task_id: 业务侧任务 id
        action_url: 点击待办跳转的 URL
        title: 待办标题
        due_at: 截止时间（ISO8601），可选

    Returns:
        dict，含 ok / todo_id / task_id / user_id / sent_at
    """
    logger.info(
        f"collab_stub.send_todo(user={user_id}, task={task_id}, url={action_url})"
    )
    return {
        "ok": True,
        "todo_id": f"TODO_{uuid.uuid4().hex[:12]}",
        "task_id": task_id,
        "user_id": user_id,
        "title": title or f"任务 {task_id}",
        "action_url": action_url,
        "due_at": due_at,
        "sent_at": _now_iso(),
    }


def create_approval(approval_data: dict[str, Any]) -> dict:
    """创建审批单（双向，等待外部审批系统回调）

    Args:
        approval_data: 审批单内容，含 applicant / title / content / approver 等

    Returns:
        dict，含 ok / approval_id / status / created_at
    """
    approval_id = _approval_id()
    applicant = approval_data.get("applicant", "unknown")
    title = approval_data.get("title", "")
    logger.info(
        f"collab_stub.create_approval(approval_id={approval_id}, "
        f"applicant={applicant}, title={title})"
    )
    record = {
        "approval_id": approval_id,
        "applicant": applicant,
        "title": title,
        "content": approval_data.get("content", ""),
        "approver": approval_data.get("approver", ""),
        "status": "PENDING",
        "created_at": _now_iso(),
        "raw": approval_data,
    }
    _APPROVAL_STORE[approval_id] = record
    return {
        "ok": True,
        "approval_id": approval_id,
        "status": "PENDING",
        "created_at": record["created_at"],
    }


def fetch_approval_status(approval_id: str) -> dict:
    """查询审批单状态

    若审批单不存在，基于 approval_id 稳定生成 Mock 状态（PENDING/APPROVED/REJECTED）。

    Args:
        approval_id: 审批单 id

    Returns:
        dict，含 approval_id / status / fetched_at
    """
    logger.info(f"collab_stub.fetch_approval_status(approval_id={approval_id})")
    record = _APPROVAL_STORE.get(approval_id)
    if record is not None:
        return {
            "approval_id": approval_id,
            "status": record["status"],
            "applicant": record["applicant"],
            "fetched_at": _now_iso(),
        }
    # 不存在：基于 approval_id 稳定生成状态
    import random
    rng = random.Random(_status_seed(approval_id))
    status = rng.choice(["PENDING", "APPROVED", "REJECTED"])
    return {
        "approval_id": approval_id,
        "status": status,
        "applicant": "unknown",
        "fetched_at": _now_iso(),
        "note": "mock_status_from_id",
    }


__all__ = [
    "send_notification",
    "send_todo",
    "create_approval",
    "fetch_approval_status",
]
