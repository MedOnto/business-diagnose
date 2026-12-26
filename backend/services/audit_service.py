"""审计服务 - 全链审计 + HMAC 签名

架构师方案 10.3 合规边界 + 13.1 可追溯：
- 100% 正式诊断可定位到数据/指标/规则/组织/模型/人工操作版本
- 审计事件 HMAC 签名防篡改
- before/after hash 支持变更比对
- AI 不得自动 PIP/淘汰/扣绩效；行为事件必须人审

v1 增强（2026-07-25 单 Agent 多 Skills 架构）：
- 新增 log_ai_generation() 记录每次 LLM 调用
- 落库到 audit_ai_generation 表
- 支持按 trace_id / agent_id / skill_id 检索
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, Optional

from loguru import logger

from models.database import db_conn
from utils.audit import compute_hash, sign_payload


# ============================================================
# 审计事件类型
# ============================================================

class AuditEventType:
    # 数据
    DATA_INGESTED = "DATA_INGESTED"
    DATA_BLOCKED = "DATA_BLOCKED"
    # 规则
    RULE_PUBLISHED = "RULE_PUBLISHED"
    RULE_SIMULATED = "RULE_SIMULATED"
    RULE_CHANGE_PROPOSED = "RULE_CHANGE_PROPOSED"
    # 运行
    RUN_STARTED = "RUN_STARTED"
    RUN_COMPLETED = "RUN_COMPLETED"
    RUN_FAILED = "RUN_FAILED"
    RUN_RETRIED = "RUN_RETRIED"
    # 案例
    CASE_PUBLISHED = "CASE_PUBLISHED"
    CASE_ESCALATED = "CASE_ESCALATED"
    CASE_CLOSED = "CASE_CLOSED"
    # 工作流
    WORKFLOW_TRANSITION = "WORKFLOW_TRANSITION"
    APPEAL_SUBMITTED = "APPEAL_SUBMITTED"
    APPEAL_DECIDED = "APPEAL_DECIDED"
    PLAN_APPROVED = "PLAN_APPROVED"
    PLAN_REJECTED = "PLAN_REJECTED"
    PLAN_CHECKPOINT_UPDATED = "PLAN_CHECKPOINT_UPDATED"  # P2 §4.7 阶段验收
    # 知识
    KNOWLEDGE_PUBLISHED = "KNOWLEDGE_PUBLISHED"
    # 权限
    LOGIN = "LOGIN"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    EXPORT = "EXPORT"
    # Agent
    AGENT_OUTPUT_BLOCKED = "AGENT_OUTPUT_BLOCKED"  # guard 拦截


# ============================================================
# 写入审计
# ============================================================

def log_audit(
    *,
    event_type: str,
    actor: Optional[str] = None,
    actor_role: Optional[str] = None,
    action: Optional[str] = None,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    before: Any = None,
    after: Any = None,
    reason: Optional[str] = None,
    trace_id: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> str:
    """写入审计事件（自动 HMAC 签名）

    返回 event_id。
    """
    event_id = f"audit_{uuid.uuid4().hex[:16]}"
    occurred_at = datetime.utcnow().isoformat()

    # 计算 before/after hash
    before_hash = compute_hash(before) if before is not None else None
    after_hash = compute_hash(after) if after is not None else None

    # 序列化 payload
    payload = {
        "event_type": event_type,
        "actor": actor,
        "action": action,
        "target_type": target_type,
        "target_id": target_id,
        "before_hash": before_hash,
        "after_hash": after_hash,
        "reason": reason,
        "metadata": metadata or {},
    }
    signature = sign_payload(payload)

    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO audit_event (
                id, event_type, occurred_at, actor, actor_role,
                action, target_type, target_id,
                before_hash, after_hash,
                reason, trace_id, metadata,
                signature, ip_address, user_agent
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id, event_type, occurred_at, actor, actor_role,
                action, target_type, target_id,
                before_hash, after_hash,
                reason, trace_id,
                json.dumps(metadata or {}, ensure_ascii=False),
                signature, ip_address, user_agent,
            ),
        )
    logger.debug(f"审计: {event_type} by {actor} on {target_type}/{target_id}")
    return event_id


# ============================================================
# 查询审计
# ============================================================

def get_audit_event(event_id: str) -> Optional[dict[str, Any]]:
    """获取单条审计事件"""
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM audit_event WHERE id = ?", (event_id,))
        row = cur.fetchone()
        return _row_to_event(dict(row)) if row else None


def list_audit_events(
    *,
    event_type: Optional[str] = None,
    actor: Optional[str] = None,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    trace_id: Optional[str] = None,
    start_at: Optional[str] = None,
    end_at: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """查询审计事件列表"""
    sql = "SELECT * FROM audit_event WHERE 1=1"
    params: list[Any] = []
    if event_type:
        sql += " AND event_type = ?"
        params.append(event_type)
    if actor:
        sql += " AND actor = ?"
        params.append(actor)
    if target_type:
        sql += " AND target_type = ?"
        params.append(target_type)
    if target_id:
        sql += " AND target_id = ?"
        params.append(target_id)
    if trace_id:
        sql += " AND trace_id = ?"
        params.append(trace_id)
    if start_at:
        sql += " AND occurred_at >= ?"
        params.append(start_at)
    if end_at:
        sql += " AND occurred_at <= ?"
        params.append(end_at)
    sql += " ORDER BY occurred_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    with db_conn() as conn:
        cur = conn.execute(sql, params)
        return [_row_to_event(dict(r)) for r in cur.fetchall()]


def get_trace(trace_id: str) -> list[dict[str, Any]]:
    """按 trace_id 获取完整调用链"""
    return list_audit_events(trace_id=trace_id, limit=1000)


# ============================================================
# 审计统计
# ============================================================

def audit_stats() -> dict[str, Any]:
    """审计事件统计"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT event_type, COUNT(*) as cnt FROM audit_event GROUP BY event_type ORDER BY cnt DESC"
        )
        by_type = {r["event_type"]: r["cnt"] for r in cur.fetchall()}
        cur = conn.execute("SELECT COUNT(*) as total FROM audit_event")
        total = cur.fetchone()["total"]
    return {
        "total": total,
        "byType": by_type,
    }


# ============================================================
# 内部
# ============================================================

def _row_to_event(row: dict[str, Any]) -> dict[str, Any]:
    if "metadata" in row and isinstance(row["metadata"], str):
        try:
            row["metadata"] = json.loads(row["metadata"])
        except (TypeError, ValueError):
            pass
    return row


# ============================================================
# v1 新增：AI Generation 审计（2026-07-25）
# ============================================================
# 落库到 audit_ai_generation 表，记录每次 LLM 调用的完整信息

def log_ai_generation(
    *,
    trace_id: Optional[str] = None,
    agent_id: Optional[str] = None,
    agent_class: Optional[str] = None,
    skill_id: Optional[str] = None,
    skill_intent: Optional[str] = None,
    model: Optional[str] = None,
    prompt_hash: Optional[str] = None,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    total_tokens: int = 0,
    latency_ms: int = 0,
    status: str = "OK",
    error_message: Optional[str] = None,
    cache_hit: int = 0,
    request_metadata: Optional[dict[str, Any]] = None,
) -> str:
    """记录一次 LLM 调用到 audit_ai_generation 表

    Args:
        trace_id: 调用追踪 ID（关联 audit_event.trace_id）
        agent_id: 调用方 Agent 名（如 "master"）
        agent_class: Agent 类名（如 "MasterAgent"）
        skill_id: 调用方 Skill 名（如 "d2_fee_red"）
        skill_intent: Skill 的 intent（如 "diagnosis_d2_red"）
        model: LLM 模型名
        prompt_hash: prompt SHA-256 哈希（不存原文）
        prompt_tokens: 输入 token 数
        completion_tokens: 输出 token 数
        total_tokens: 总 token 数
        latency_ms: 调用耗时（毫秒）
        status: 状态（OK / TIMEOUT / ERROR / RATE_LIMITED / CACHED）
        error_message: 错误信息（失败时）
        cache_hit: 是否命中缓存（0/1）
        request_metadata: 额外上下文（temperature / max_tokens / agent_id / skill_id 等）

    Returns:
        record_id
    """
    record_id = f"aigen_{uuid.uuid4().hex[:16]}"
    occurred_at = datetime.utcnow().isoformat()

    try:
        with db_conn() as conn:
            conn.execute(
                """
                INSERT INTO audit_ai_generation (
                    id, occurred_at, trace_id, agent_id, agent_class,
                    skill_id, skill_intent, model, prompt_hash,
                    prompt_tokens, completion_tokens, total_tokens,
                    latency_ms, status, error_message, cache_hit,
                    request_metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record_id, occurred_at, trace_id, agent_id, agent_class,
                    skill_id, skill_intent, model, prompt_hash,
                    prompt_tokens, completion_tokens, total_tokens,
                    latency_ms, status, error_message, cache_hit,
                    json.dumps(request_metadata or {}, ensure_ascii=False),
                ),
            )
        logger.debug(
            f"AI 审计: agent={agent_id} skill={skill_id} status={status} "
            f"tokens={total_tokens} latency={latency_ms}ms"
        )
        return record_id
    except Exception as e:
        # 审计失败不影响主流程
        logger.warning(f"audit_ai_generation 落库失败: {e}")
        return record_id


def list_ai_generations(
    *,
    trace_id: Optional[str] = None,
    agent_id: Optional[str] = None,
    skill_id: Optional[str] = None,
    status: Optional[str] = None,
    start_at: Optional[str] = None,
    end_at: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """查询 LLM 调用记录列表

    Args:
        trace_id: 按 trace_id 过滤
        agent_id: 按 agent 名过滤
        skill_id: 按 skill 名过滤
        status: 按状态过滤（OK / ERROR / RATE_LIMITED）
        start_at: 起始时间（含）
        end_at: 结束时间（含）
        limit: 返回条数上限
        offset: 偏移量

    Returns:
        记录列表
    """
    sql = "SELECT * FROM audit_ai_generation WHERE 1=1"
    params: list[Any] = []
    if trace_id:
        sql += " AND trace_id = ?"
        params.append(trace_id)
    if agent_id:
        sql += " AND agent_id = ?"
        params.append(agent_id)
    if skill_id:
        sql += " AND skill_id = ?"
        params.append(skill_id)
    if status:
        sql += " AND status = ?"
        params.append(status)
    if start_at:
        sql += " AND occurred_at >= ?"
        params.append(start_at)
    if end_at:
        sql += " AND occurred_at <= ?"
        params.append(end_at)
    sql += " ORDER BY occurred_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    with db_conn() as conn:
        cur = conn.execute(sql, params)
        return [_row_to_ai(dict(r)) for r in cur.fetchall()]


def get_ai_generation(record_id: str) -> Optional[dict[str, Any]]:
    """获取单条 AI 审计记录"""
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM audit_ai_generation WHERE id = ?", (record_id,))
        row = cur.fetchone()
        return _row_to_ai(dict(row)) if row else None


def ai_generation_stats(
    *,
    start_at: Optional[str] = None,
    end_at: Optional[str] = None,
    agent_id: Optional[str] = None,
) -> dict[str, Any]:
    """AI 调用统计"""
    where = "WHERE 1=1"
    params: list[Any] = []
    if start_at:
        where += " AND occurred_at >= ?"
        params.append(start_at)
    if end_at:
        where += " AND occurred_at <= ?"
        params.append(end_at)
    if agent_id:
        where += " AND agent_id = ?"
        params.append(agent_id)

    with db_conn() as conn:
        # 1. 按状态统计
        cur = conn.execute(
            f"SELECT status, COUNT(*) as cnt FROM audit_ai_generation {where} GROUP BY status",
            params,
        )
        by_status = {r["status"]: r["cnt"] for r in cur.fetchall()}

        # 2. 按 agent 统计
        cur = conn.execute(
            f"SELECT agent_id, COUNT(*) as cnt, COALESCE(SUM(total_tokens), 0) as tokens "
            f"FROM audit_ai_generation {where} GROUP BY agent_id",
            params,
        )
        by_agent = {
            r["agent_id"]: {"calls": r["cnt"], "tokens": r["tokens"]}
            for r in cur.fetchall()
        }

        # 3. 总量
        cur = conn.execute(
            f"SELECT COUNT(*) as total, COALESCE(SUM(total_tokens), 0) as tokens, "
            f"COALESCE(AVG(latency_ms), 0) as avg_latency "
            f"FROM audit_ai_generation {where}",
            params,
        )
        row = cur.fetchone()

    return {
        "total_calls": row["total"],
        "total_tokens": row["tokens"],
        "avg_latency_ms": round(row["avg_latency"], 2),
        "by_status": by_status,
        "by_agent": by_agent,
    }


def _row_to_ai(row: dict[str, Any]) -> dict[str, Any]:
    """行转 dict（解析 request_metadata JSON）"""
    if "request_metadata" in row and isinstance(row["request_metadata"], str):
        try:
            row["request_metadata"] = json.loads(row["request_metadata"])
        except (TypeError, ValueError):
            pass
    return row
