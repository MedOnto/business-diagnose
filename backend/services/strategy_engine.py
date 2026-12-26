"""策略引擎（P0-1 阶段 2026-07-25 招待费聚焦 → 多项目支撑）

提供：
- 策略主数据 CRUD
- 策略版本管理（DRAFT → APPROVED → ACTIVE）
- 策略动作（自动化执行单元）CRUD
- 规则-策略联动：给定 RuleResult 推荐匹配的策略

scope / spec 字段均为 JSON 文本，字段约定：
- scope: {"color":["RED","BLACK"], "classification":["RISK"], "responseLevel":["P0","P1"], "domain":["D2.ENT"]}
- spec:  {"trigger":"fee_ratio>0.04", "target_metric":"D2_RATE", "success_criteria":"ratio<0.025", "valid_period":"30d"}
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, Optional

from loguru import logger

from models.database import db_conn


# ============================================================
# 工具函数
# ============================================================

def _now() -> str:
    return datetime.now().isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def _parse_json_or_default(value: Optional[str], default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return default


# ============================================================
# 策略主数据 CRUD
# ============================================================

def create_strategy(
    project_version_id: str,
    code: str,
    name: str,
    scope: Optional[dict[str, Any]] = None,
    description: Optional[str] = None,
) -> str:
    """创建策略主数据（DRAFT 状态）"""
    strategy_id = _new_id("s")
    scope_json = json.dumps(scope or {}, ensure_ascii=False)
    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO strategy
            (id, project_version_id, code, name, scope, status, description, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'DRAFT', ?, ?, ?)
            """,
            (strategy_id, project_version_id, code, name, scope_json,
             description or "", _now(), _now()),
        )
    logger.info(f"创建策略: {strategy_id} (pv={project_version_id}, code={code})")
    return strategy_id


def list_strategies(
    project_version_id: Optional[str] = None,
    status: Optional[str] = None,
) -> list[dict[str, Any]]:
    """列出策略（按 project_version_id + status 过滤）"""
    sql = "SELECT * FROM strategy WHERE 1=1"
    params: list[Any] = []
    if project_version_id:
        sql += " AND project_version_id = ?"
        params.append(project_version_id)
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY created_at DESC"

    with db_conn() as conn:
        cur = conn.execute(sql, tuple(params))
        results = []
        for row in cur.fetchall():
            r = dict(row)
            r["scope"] = _parse_json_or_default(r.get("scope"), {})
            results.append(r)
    return results


def get_strategy(strategy_id: str) -> Optional[dict[str, Any]]:
    """获取单个策略详情（含 scope 解析）"""
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM strategy WHERE id = ?", (strategy_id,))
        row = cur.fetchone()
        if not row:
            return None
        r = dict(row)
        r["scope"] = _parse_json_or_default(r.get("scope"), {})
        return r


def update_strategy_status(
    strategy_id: str,
    status: str,
    actor: Optional[str] = None,
) -> None:
    """更新策略状态（DRAFT / ACTIVE / RETIRED）"""
    with db_conn() as conn:
        conn.execute(
            "UPDATE strategy SET status = ?, updated_at = ? WHERE id = ?",
            (status, _now(), strategy_id),
        )
    logger.info(f"策略状态更新: {strategy_id} -> {status} (actor={actor})")


def delete_strategy(strategy_id: str) -> None:
    """级联删除策略主数据及其版本/动作"""
    with db_conn() as conn:
        # 先找所有 version id
        cur = conn.execute(
            "SELECT id FROM strategy_version WHERE strategy_id = ?", (strategy_id,)
        )
        version_ids = [r["id"] for r in cur.fetchall()]
        # 删 action
        for vid in version_ids:
            conn.execute(
                "DELETE FROM strategy_action WHERE strategy_version_id = ?", (vid,)
            )
        # 删 version
        conn.execute(
            "DELETE FROM strategy_version WHERE strategy_id = ?", (strategy_id,)
        )
        # 删主数据
        conn.execute("DELETE FROM strategy WHERE id = ?", (strategy_id,))
    logger.info(f"策略级联删除: {strategy_id} (含 {len(version_ids)} 个版本)")


# ============================================================
# 策略版本
# ============================================================

def create_strategy_version(
    strategy_id: str,
    version: str,
    spec: dict[str, Any],
    change_note: Optional[str] = None,
    effective_from: Optional[str] = None,
) -> str:
    """新建策略版本（DRAFT 状态）"""
    version_id = _new_id("sv")
    spec_json = json.dumps(spec, ensure_ascii=False)
    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO strategy_version
            (id, strategy_id, version, spec, effective_from, approval_status,
             change_note, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'DRAFT', ?, ?, ?)
            """,
            (version_id, strategy_id, version, spec_json,
             effective_from or _now(), change_note or "", _now(), _now()),
        )
    logger.info(f"创建策略版本: {version_id} (strategy={strategy_id}, version={version})")
    return version_id


def list_versions(strategy_id: str) -> list[dict[str, Any]]:
    """列出策略的所有版本"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM strategy_version WHERE strategy_id = ? ORDER BY created_at DESC",
            (strategy_id,),
        )
        results = []
        for row in cur.fetchall():
            r = dict(row)
            r["spec"] = _parse_json_or_default(r.get("spec"), {})
            results.append(r)
    return results


def get_version(version_id: str) -> Optional[dict[str, Any]]:
    """获取单个版本详情"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM strategy_version WHERE id = ?", (version_id,)
        )
        row = cur.fetchone()
        if not row:
            return None
        r = dict(row)
        r["spec"] = _parse_json_or_default(r.get("spec"), {})
        return r


def publish_version(version_id: str, approver: str) -> None:
    """发布版本：DRAFT → APPROVED → ACTIVE（一次性）"""
    now = _now()
    with db_conn() as conn:
        conn.execute(
            """
            UPDATE strategy_version
            SET approval_status = 'ACTIVE', approved_by = ?, approved_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (approver, now, now, version_id),
        )
        # 主策略状态联动：取 strategy_id，把 strategy.status 也设为 ACTIVE
        cur = conn.execute(
            "SELECT strategy_id FROM strategy_version WHERE id = ?", (version_id,)
        )
        row = cur.fetchone()
        if row:
            conn.execute(
                "UPDATE strategy SET status = 'ACTIVE', updated_at = ? WHERE id = ?",
                (now, row["strategy_id"]),
            )
    logger.info(f"策略版本发布: {version_id} (approver={approver})")


def retire_version(version_id: str, actor: str) -> None:
    """下线版本：ACTIVE → RETIRED"""
    with db_conn() as conn:
        conn.execute(
            "UPDATE strategy_version SET approval_status = 'RETIRED', updated_at = ? WHERE id = ?",
            (_now(), version_id),
        )
    logger.info(f"策略版本下线: {version_id} (actor={actor})")


# ============================================================
# 策略动作
# ============================================================

def add_action(
    strategy_version_id: str,
    action_type: str,
    target: Optional[str] = None,
    params: Optional[dict[str, Any]] = None,
    sort_order: int = 0,
    enabled: bool = True,
) -> str:
    """添加策略动作

    action_type: EMAIL / SMS / HOOK / UPDATE_FIELD / CREATE_TASK
    """
    action_id = _new_id("sa")
    params_json = json.dumps(params or {}, ensure_ascii=False)
    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO strategy_action
            (id, strategy_version_id, action_type, target, params, enabled, sort_order, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (action_id, strategy_version_id, action_type, target or "",
             params_json, 1 if enabled else 0, sort_order, _now()),
        )
    logger.debug(f"添加策略动作: {action_id} ({action_type} -> {target})")
    return action_id


def list_actions(strategy_version_id: str) -> list[dict[str, Any]]:
    """列出某版本的所有动作"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM strategy_action WHERE strategy_version_id = ? ORDER BY sort_order",
            (strategy_version_id,),
        )
        results = []
        for row in cur.fetchall():
            r = dict(row)
            r["params"] = _parse_json_or_default(r.get("params"), {})
            results.append(r)
    return results


def delete_action(action_id: str) -> None:
    """删除动作"""
    with db_conn() as conn:
        conn.execute("DELETE FROM strategy_action WHERE id = ?", (action_id,))


# ============================================================
# 规则-策略联动（核心 P0-1 入口）
# ============================================================

def _scope_matches(scope: dict[str, Any], rule_result: dict[str, Any]) -> bool:
    """检查 rule_result 是否在策略 scope 内

    scope 字段是数组（如 color=["RED","BLACK"]），任意一项匹配即 true。
    空数组 / None 字段表示不限制。
    """
    if not scope:
        return True
    for key, allowed in scope.items():
        if not allowed:
            continue
        actual = rule_result.get(key)
        if actual is None:
            continue
        if actual not in allowed:
            return False
    return True


def recommend_strategies(
    *,
    project_version_id: str,
    rule_result: dict[str, Any],
    subject_id: Optional[str] = None,
) -> list[dict[str, Any]]:
    """根据规则命中结果推荐匹配的策略

    Args:
        project_version_id: 项目版本 ID
        rule_result: 规则评估结果 {color, classification, responseLevel, domain, ...}
        subject_id: 诊断主体（PERSON/ORG），用于审计

    Returns:
        命中的策略列表（每条含 strategy 主数据 + 当前 ACTIVE 版本 + 动作列表）

    匹配逻辑：
    1. 查 strategy WHERE project_version_id = ? AND status = 'ACTIVE'
    2. 对每条 ACTIVE strategy，取其最新 ACTIVE version
    3. 解析 scope JSON，与 rule_result 字段做交集匹配
    4. 返回所有匹配项
    """
    candidates = list_strategies(project_version_id=project_version_id, status="ACTIVE")
    matched: list[dict[str, Any]] = []

    for s in candidates:
        scope = s.get("scope") or {}
        if not _scope_matches(scope, rule_result):
            continue

        # 取最新 ACTIVE version
        versions = list_versions(s["id"])
        active_v = next(
            (v for v in versions if v.get("approval_status") == "ACTIVE"),
            None,
        )
        if not active_v:
            continue

        actions = list_actions(active_v["id"])
        matched.append({
            "strategy": s,
            "version": active_v,
            "actions": actions,
            "match_score": _compute_match_score(scope, rule_result),
        })

    # 按 match_score 降序
    matched.sort(key=lambda x: x.get("match_score", 0), reverse=True)

    # 发布事件
    try:
        from services.event_bus import publish_event, EventType
        publish_event(
            EventType.WORKFLOW_TRANSITION,  # 复用 transition 事件类别
            metadata={
                "action": "strategy.recommend",
                "project_version_id": project_version_id,
                "subject_id": subject_id,
                "rule_result": rule_result,
                "matched_count": len(matched),
            },
        )
    except Exception as e:
        logger.debug(f"发布 strategy.recommend 事件失败: {e}")

    return matched


def _compute_match_score(scope: dict[str, Any], rule_result: dict[str, Any]) -> float:
    """简单匹配分数：scope 越精确分数越高"""
    if not scope:
        return 0.0
    total = 0
    hits = 0
    for key, allowed in scope.items():
        if not allowed:
            continue
        total += 1
        actual = rule_result.get(key)
        if actual is not None and actual in allowed:
            hits += 1
    return hits / total if total else 0.0


__all__ = [
    # 主数据
    "create_strategy",
    "list_strategies",
    "get_strategy",
    "update_strategy_status",
    "delete_strategy",
    # 版本
    "create_strategy_version",
    "list_versions",
    "get_version",
    "publish_version",
    "retire_version",
    # 动作
    "add_action",
    "list_actions",
    "delete_action",
    # 规则联动
    "recommend_strategies",
]
