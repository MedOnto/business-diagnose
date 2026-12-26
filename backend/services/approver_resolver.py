"""审批人解析服务 - C1 阶段（2026-07-25 招待费聚焦）

基于 person.position_type 动态指派审批人：
- 医药代表（REP）→ 地区经理（DISTRICT_MGR）
- 地区经理（DISTRICT_MGR）→ 区域经理（REGION_MGR）
- 区域经理（REGION_MGR）→ 大区经理（BIG_REGION_MGR）

C 阶段目标：审批流真实化（之前是固定写死角色）
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any, Optional

from loguru import logger

from models.database import db_conn


# ============================================================
# 角色层级映射（position_type → 审批角色）
# ============================================================

# 业务角色 → 数据库 position_type
POSITION_TYPE_MAP: dict[str, list[str]] = {
    "REP": ["医药代表", "医药代表-YK", "销售代表", "代表"],
    "DISTRICT_MGR": ["地区经理", "地办经理", "DistrictManager"],
    "REGION_MGR": ["区域经理", "大区经理助理", "RegionManager"],
    "BIG_REGION_MGR": ["大区经理", "BU 负责人", "BigRegionManager"],
    "ADMIN_DEPT": ["管理员", "Admin", "ADMIN"],
}

# 审批流类型 → 上级角色映射
APPROVER_BY_FLOW: dict[str, dict[str, str]] = {
    # C 流：医药代表提交计划 → 地区经理审批
    "C": {
        "REP": "DISTRICT_MGR",
        "DISTRICT_MGR": "DISTRICT_MGR",  # 自审
    },
    # A 流：地区经理提交 → 区域经理审批
    "A": {
        "DISTRICT_MGR": "REGION_MGR",
        "REGION_MGR": "REGION_MGR",
    },
    # B 流：区域经理提交 → 大区经理审批
    "B": {
        "REGION_MGR": "BIG_REGION_MGR",
        "BIG_REGION_MGR": "BIG_REGION_MGR",
    },
}

# 业务线优先：同 org 内优先同业务线的管理者
BUSINESS_LINE_FALLBACK = True


@dataclass
class Approver:
    """审批人解析结果"""
    user_id: Optional[str] = None  # 系统用户 ID
    person_id: Optional[str] = None  # 业务人员 ID
    name: Optional[str] = None
    role: str = ""  # DISTRICT_MGR / REGION_MGR / ...
    position_type: Optional[str] = None
    org_id: Optional[str] = None  # 审批人所在组织
    source: str = "resolved"  # resolved / fallback / admin


def _position_types_for_role(role: str) -> list[str]:
    """获取角色对应的所有 position_type 候选值"""
    return POSITION_TYPE_MAP.get(role, [])


def _org_ancestor_ids(org_id: Optional[str]) -> list[str]:
    """返回 org_id 自身 + 各级 parent_id（从下到上）"""
    if not org_id:
        return []
    chain: list[str] = []
    cur_id: Optional[str] = org_id
    with db_conn() as conn:
        for _ in range(8):  # 防成环，最多向上 8 层
            if not cur_id:
                break
            chain.append(cur_id)
            row = conn.execute(
                "SELECT parent_id FROM organization WHERE id = ?", (cur_id,)
            ).fetchone()
            cur_id = row["parent_id"] if row else None
    return chain


def _find_approver_in_org(
    org_id: Optional[str],
    business_line: Optional[str],
    target_role: str,
) -> Optional[dict[str, Any]]:
    """在指定组织链中查找审批人

    查找策略：
    1. 先在 subject 的 org_id（及各级 parent）内找 position_type 匹配的人员
    2. 同业务线优先
    3. 找不到则全局兜底（任意同角色）
    """
    position_types = _position_types_for_role(target_role)
    if not position_types:
        return None
    placeholders = ",".join("?" for _ in position_types)
    pos_params: list[Any] = list(position_types)

    # 1) 走组织链（district → region → big_region）逐级向上找
    if org_id:
        ancestor_chain = _org_ancestor_ids(org_id)
        if ancestor_chain:
            org_placeholders = ",".join("?" for _ in ancestor_chain)
            sql = f"""
                SELECT pa.org_id, p.id, p.name, p.position_type, p.business_line, p.status
                FROM person p
                JOIN position_assignment pa
                  ON pa.person_id = p.id AND pa.is_current = 1
                WHERE p.position_type IN ({placeholders})
                  AND p.status = 'ACTIVE'
                  AND pa.org_id IN ({org_placeholders})
            """
            params: list[Any] = pos_params + ancestor_chain
            if business_line and BUSINESS_LINE_FALLBACK:
                sql_with_bl = sql + " AND p.business_line = ? ORDER BY pa.org_id LIMIT 1"
                params_bl = params + [business_line]
                sql_no_bl = sql + " ORDER BY pa.org_id LIMIT 1"
            else:
                sql_with_bl = sql + " ORDER BY pa.org_id LIMIT 1"
                params_bl = params

            with db_conn() as conn:
                if business_line and BUSINESS_LINE_FALLBACK:
                    cur = conn.execute(sql_with_bl, params_bl)
                    row = cur.fetchone()
                    if row:
                        return dict(row)
                    cur = conn.execute(sql_no_bl, params)
                    row = cur.fetchone()
                    if row:
                        return dict(row)
                else:
                    cur = conn.execute(sql_with_bl, params_bl)
                    row = cur.fetchone()
                    if row:
                        return dict(row)

    # 2) 全局兜底：找任意同角色
    sql_global = f"""
        SELECT id, name, position_type, business_line, status
        FROM person
        WHERE position_type IN ({placeholders})
          AND status = 'ACTIVE'
    """
    with db_conn() as conn:
        if business_line and BUSINESS_LINE_FALLBACK:
            cur = conn.execute(
                sql_global + " AND business_line = ? ORDER BY id LIMIT 1",
                pos_params + [business_line],
            )
            row = cur.fetchone()
            if row:
                return dict(row)
        cur = conn.execute(sql_global + " ORDER BY id LIMIT 1", pos_params)
        row = cur.fetchone()
        if row:
            return dict(row)
    return None


def resolve_approver(
    *,
    subject_position_type: Optional[str] = None,
    subject_business_line: Optional[str] = None,
    subject_org_id: Optional[str] = None,
    flow_type: str = "C",
    fallback_to_admin: bool = True,
) -> Approver:
    """根据流程发起人信息动态解析审批人

    Args:
        subject_position_type: 发起人 position_type（如"医药代表"）
        subject_business_line: 发起人业务线（如"心脑"）
        subject_org_id: 发起人所在组织 ID
        flow_type: 审批流类型（C / A / B）
        fallback_to_admin: 找不到时是否降级到 ADMIN

    Returns:
        Approver 对象，包含解析到的审批人信息
    """
    # 1. 识别发起人角色
    subject_role = None
    for role, pos_list in POSITION_TYPE_MAP.items():
        if subject_position_type and subject_position_type in pos_list:
            subject_role = role
            break

    if subject_role is None:
        logger.warning(f"未知 subject_position_type: {subject_position_type}")
        if fallback_to_admin:
            return _fallback_to_admin("unknown_position_type")
        return Approver(role="UNKNOWN", source="none")

    # 2. 查 flow_type 对应的目标角色
    target_role = APPROVER_BY_FLOW.get(flow_type, {}).get(subject_role)
    if target_role is None:
        # 默认：升级一级
        hierarchy = ["REP", "DISTRICT_MGR", "REGION_MGR", "BIG_REGION_MGR"]
        try:
            idx = hierarchy.index(subject_role)
            if idx + 1 < len(hierarchy):
                target_role = hierarchy[idx + 1]
            else:
                target_role = "BIG_REGION_MGR"
        except ValueError:
            target_role = "DISTRICT_MGR"

    # 3. 查找审批人
    approver_row = _find_approver_in_org(
        org_id=subject_org_id,
        business_line=subject_business_line,
        target_role=target_role,
    )

    if approver_row is None:
        # 4. 全局兜底：找任意同角色
        approver_row = _find_approver_in_org(
            org_id=None,
            business_line=None,
            target_role=target_role,
        )

    if approver_row is None:
        if fallback_to_admin:
            return _fallback_to_admin(f"no_approver_for_role={target_role}")
        return Approver(role=target_role, source="none")

    return Approver(
        person_id=approver_row.get("id"),
        name=approver_row.get("name"),
        role=target_role,
        position_type=approver_row.get("position_type"),
        source="resolved",
    )


def _fallback_to_admin(reason: str) -> Approver:
    """降级到 ADMIN 审批人"""
    logger.warning(f"resolve_approver 降级到 ADMIN: {reason}")
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT id, name, position_type FROM person WHERE position_type IN (?, ?, ?) AND status = 'ACTIVE' LIMIT 1",
            ("管理员", "Admin", "ADMIN"),
        )
        row = cur.fetchone()
    if row:
        return Approver(
            person_id=row["id"],
            name=row["name"],
            role="ADMIN_DEPT",
            position_type=row["position_type"],
            source="fallback",
        )
    return Approver(role="ADMIN_DEPT", source="fallback_none")


def resolve_approver_for_workflow(
    workflow_id: str,
    flow_type: Optional[str] = None,
) -> Approver:
    """基于已有工作流实例解析审批人

    从 workflow_instance + diagnostic_case + person + position_assignment 表
    关联查询出发起人信息（org_id 通过 position_assignment 拿）。
    """
    with db_conn() as conn:
        cur = conn.execute(
            """
            SELECT
                w.id AS workflow_id,
                w.flow_type,
                w.case_id,
                dc.subject_id,
                dc.subject_type,
                p.position_type AS subject_position_type,
                p.business_line AS subject_business_line,
                pa.org_id AS subject_org_id
            FROM workflow_instance w
            JOIN diagnostic_case dc ON dc.id = w.case_id
            LEFT JOIN person p ON p.id = dc.subject_id
            LEFT JOIN position_assignment pa
              ON pa.person_id = dc.subject_id AND pa.is_current = 1
            WHERE w.id = ?
            """,
            (workflow_id,),
        )
        row = cur.fetchone()
    if not row:
        return Approver(role="UNKNOWN", source="workflow_not_found")

    return resolve_approver(
        subject_position_type=row.get("subject_position_type"),
        subject_business_line=row.get("subject_business_line"),
        subject_org_id=row.get("subject_org_id"),
        flow_type=flow_type or row.get("flow_type") or "C",
    )


# ============================================================
# 集成入口：替换 create_task 的固定 assignee_role
# ============================================================

def assign_approver_to_task(
    workflow_id: str,
    action: str,
    due_at: Optional[str] = None,
    priority: str = "P1",
    payload: Optional[dict[str, Any]] = None,
) -> str:
    """为工作流创建审批/通知待办（动态解析审批人）

    这是对 task_service.create_task 的 wrapper，但增加了：
    1. 自动调用 resolve_approver 解析审批人
    2. 写入 assignee_person_id（不只是 role）
    3. 记录解析路径（resolved / fallback / admin）到 payload

    Returns:
        task_id
    """
    from services.task_service import create_task

    approver = resolve_approver_for_workflow(workflow_id)

    enriched_payload = dict(payload or {})
    enriched_payload["approver_resolution"] = {
        "role": approver.role,
        "person_id": approver.person_id,
        "name": approver.name,
        "source": approver.source,
    }

    task_id = create_task(
        workflow_id=workflow_id,
        assignee_role=approver.role,
        assignee_person_id=approver.person_id,
        action=action,
        due_at=due_at,
        priority=priority,
        payload=enriched_payload,
    )
    return task_id


__all__ = [
    "Approver",
    "resolve_approver",
    "resolve_approver_for_workflow",
    "assign_approver_to_task",
    "POSITION_TYPE_MAP",
    "APPROVER_BY_FLOW",
]
