"""审批流模板服务（P0-3 阶段 2026-07-25 招待费聚焦 → 多项目支撑）

提供：
- workflow_template CRUD
- workflow_stage CRUD（多级审批阶段）
- resolve_flow_for_case：按 case 动态解析审批流及多级阶段
- 三级兜底：项目级模板 → 全局默认模板 → APPROVAL_FLOWS 硬编码
- 与 approver_resolver 联动：把 stage 解析成实际审批人

设计原则：
- 单项目可独占 workflow_template（project_id 非空）
- NULL project_id 表示全局默认
- 同一 project + flow_type 只有一个 is_default=1
- 多级阶段按 stage_order 排序，condition_expr 为空字符串/None 视为不跳过
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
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
# 数据类
# ============================================================

@dataclass
class WorkflowStage:
    """审批流阶段"""
    id: str
    template_id: str
    stage_order: int
    stage_name: str
    approver_role: str
    approver_position_type: Optional[str] = None
    sla_hours: int = 48
    allow_auto_approve: bool = True
    condition_expr: Optional[str] = None


@dataclass
class ResolvedFlow:
    """解析后的审批流"""
    template_id: str
    template_code: str
    flow_type: str
    project_id: Optional[str] = None
    is_project_specific: bool = False
    stages: list[WorkflowStage] = field(default_factory=list)
    source: str = "fallback"  # project / global / hardcoded
    description: str = ""


# ============================================================
# Workflow Template CRUD
# ============================================================

def create_template(
    code: str,
    name: str,
    flow_type: str,
    *,
    project_id: Optional[str] = None,
    subject_role: Optional[str] = None,
    approver_role: Optional[str] = None,
    cc_roles: Optional[list[str]] = None,
    sla_hours: int = 48,
    is_default: bool = False,
    description: Optional[str] = None,
) -> str:
    """创建审批流模板

    Args:
        code: 业务码（如 WT_C_DEFAULT）
        name: 模板名
        flow_type: C / A / B
        project_id: NULL=全局默认，非NULL=项目独占
        subject_role: 发起人角色
        approver_role: 默认审批人角色（多级时为最后一级）
        cc_roles: 抄送角色列表
        sla_hours: SLA 小时数
        is_default: 是否默认
        description: 描述
    """
    template_id = _new_id("wt")
    cc_json = json.dumps(cc_roles or [], ensure_ascii=False)
    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO workflow_template
            (id, project_id, code, name, flow_type, subject_role, approver_role,
             cc_roles, sla_hours, is_default, description, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                template_id, project_id, code, name, flow_type,
                subject_role or "", approver_role or "", cc_json,
                sla_hours, 1 if is_default else 0, description or "",
                _now(), _now(),
            ),
        )
    logger.info(
        f"创建审批流模板: {template_id} (code={code}, project={project_id}, flow={flow_type})"
    )
    return template_id


def list_templates(
    project_id: Optional[str] = None,
    flow_type: Optional[str] = None,
    include_global: bool = True,
) -> list[dict[str, Any]]:
    """列出审批流模板

    Args:
        project_id: 项目 ID（None 表示查全局）
        flow_type: 流程类型过滤
        include_global: 是否同时返回全局默认模板
    """
    sql = "SELECT * FROM workflow_template WHERE 1=1"
    params: list[Any] = []

    if project_id is not None:
        if include_global:
            sql += " AND (project_id = ? OR project_id IS NULL)"
            params.append(project_id)
        else:
            sql += " AND project_id = ?"
            params.append(project_id)
    else:
        # 只查全局
        sql += " AND project_id IS NULL"

    if flow_type:
        sql += " AND flow_type = ?"
        params.append(flow_type)
    sql += " ORDER BY is_default DESC, created_at DESC"

    with db_conn() as conn:
        cur = conn.execute(sql, tuple(params))
        results = []
        for row in cur.fetchall():
            r = dict(row)
            r["cc_roles"] = _parse_json_or_default(r.get("cc_roles"), [])
            results.append(r)
    return results


def get_template(template_id: str) -> Optional[dict[str, Any]]:
    """获取模板详情"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM workflow_template WHERE id = ?", (template_id,)
        )
        row = cur.fetchone()
        if not row:
            return None
        r = dict(row)
        r["cc_roles"] = _parse_json_or_default(r.get("cc_roles"), [])
        return r


def get_default_template(
    project_id: Optional[str],
    flow_type: str,
) -> Optional[dict[str, Any]]:
    """获取项目级 default 模板（优先），否则全局 default 模板

    Args:
        project_id: 项目 ID（None 或 "" 表示查全局 default）
    """
    with db_conn() as conn:
        if project_id:
            # 1. 项目级 default
            cur = conn.execute(
                """
                SELECT * FROM workflow_template
                WHERE project_id = ? AND flow_type = ? AND is_default = 1
                LIMIT 1
                """,
                (project_id, flow_type),
            )
            row = cur.fetchone()
            if row:
                r = dict(row)
                r["cc_roles"] = _parse_json_or_default(r.get("cc_roles"), [])
                return r
            # 项目级无 default，回退到全局
        # 2. 全局 default（project_id IS NULL）
        cur = conn.execute(
            """
            SELECT * FROM workflow_template
            WHERE project_id IS NULL AND flow_type = ? AND is_default = 1
            LIMIT 1
            """,
            (flow_type,),
        )
        row = cur.fetchone()
        if not row:
            return None
        r = dict(row)
        r["cc_roles"] = _parse_json_or_default(r.get("cc_roles"), [])
        return r


def get_project_default_template(
    project_id: str,
    flow_type: str,
) -> Optional[dict[str, Any]]:
    """仅查项目级 default 模板（不查全局）

    与 get_default_template 区别：本函数不会回退到全局 default
    """
    with db_conn() as conn:
        cur = conn.execute(
            """
            SELECT * FROM workflow_template
            WHERE project_id = ? AND flow_type = ? AND is_default = 1
            LIMIT 1
            """,
            (project_id, flow_type),
        )
        row = cur.fetchone()
        if not row:
            return None
        r = dict(row)
        r["cc_roles"] = _parse_json_or_default(r.get("cc_roles"), [])
        return r


def get_global_default_template(flow_type: str) -> Optional[dict[str, Any]]:
    """仅查全局 default 模板"""
    with db_conn() as conn:
        cur = conn.execute(
            """
            SELECT * FROM workflow_template
            WHERE project_id IS NULL AND flow_type = ? AND is_default = 1
            LIMIT 1
            """,
            (flow_type,),
        )
        row = cur.fetchone()
        if not row:
            return None
        r = dict(row)
        r["cc_roles"] = _parse_json_or_default(r.get("cc_roles"), [])
        return r


def get_template_by_code(
    code: str,
    project_id: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """按 code + project_id 查模板（用于 seed 幂等检查）

    Args:
        code: 模板业务码
        project_id: 项目 ID（None 表示全局）
    """
    with db_conn() as conn:
        if project_id is None:
            cur = conn.execute(
                "SELECT * FROM workflow_template WHERE project_id IS NULL AND code = ? LIMIT 1",
                (code,),
            )
        else:
            cur = conn.execute(
                "SELECT * FROM workflow_template WHERE project_id = ? AND code = ? LIMIT 1",
                (project_id, code),
            )
        row = cur.fetchone()
        if not row:
            return None
        r = dict(row)
        r["cc_roles"] = _parse_json_or_default(r.get("cc_roles"), [])
        return r


def update_template(
    template_id: str,
    *,
    name: Optional[str] = None,
    sla_hours: Optional[int] = None,
    is_default: Optional[bool] = None,
    description: Optional[str] = None,
    cc_roles: Optional[list[str]] = None,
) -> None:
    """更新模板字段（局部更新）"""
    updates: list[str] = []
    params: list[Any] = []
    if name is not None:
        updates.append("name = ?")
        params.append(name)
    if sla_hours is not None:
        updates.append("sla_hours = ?")
        params.append(sla_hours)
    if is_default is not None:
        updates.append("is_default = ?")
        params.append(1 if is_default else 0)
    if description is not None:
        updates.append("description = ?")
        params.append(description)
    if cc_roles is not None:
        updates.append("cc_roles = ?")
        params.append(json.dumps(cc_roles, ensure_ascii=False))
    if not updates:
        return
    updates.append("updated_at = ?")
    params.append(_now())
    params.append(template_id)
    with db_conn() as conn:
        conn.execute(
            f"UPDATE workflow_template SET {', '.join(updates)} WHERE id = ?",
            tuple(params),
        )


def delete_template(template_id: str) -> None:
    """级联删除模板及其所有 stages"""
    with db_conn() as conn:
        conn.execute("DELETE FROM workflow_stage WHERE template_id = ?", (template_id,))
        conn.execute("DELETE FROM workflow_template WHERE id = ?", (template_id,))
    logger.info(f"审批流模板级联删除: {template_id}")


# ============================================================
# Workflow Stage CRUD
# ============================================================

def add_stage(
    template_id: str,
    stage_order: int,
    stage_name: str,
    approver_role: str,
    *,
    approver_position_type: Optional[str] = None,
    sla_hours: int = 48,
    allow_auto_approve: bool = True,
    condition_expr: Optional[str] = None,
) -> str:
    """为模板添加一个审批阶段"""
    stage_id = _new_id("wst")
    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO workflow_stage
            (id, template_id, stage_order, stage_name, approver_role,
             approver_position_type, sla_hours, allow_auto_approve,
             condition_expr, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                stage_id, template_id, stage_order, stage_name, approver_role,
                approver_position_type or "", sla_hours,
                1 if allow_auto_approve else 0,
                condition_expr or "", _now(),
            ),
        )
    logger.info(
        f"添加审批阶段: {stage_id} (template={template_id}, order={stage_order}, role={approver_role})"
    )
    return stage_id


def list_stages(template_id: str) -> list[WorkflowStage]:
    """列出模板的所有阶段（按 stage_order 升序）"""
    with db_conn() as conn:
        cur = conn.execute(
            """
            SELECT * FROM workflow_stage
            WHERE template_id = ?
            ORDER BY stage_order ASC
            """,
            (template_id,),
        )
        stages = []
        for row in cur.fetchall():
            stages.append(
                WorkflowStage(
                    id=row["id"],
                    template_id=row["template_id"],
                    stage_order=row["stage_order"],
                    stage_name=row["stage_name"],
                    approver_role=row["approver_role"],
                    approver_position_type=row.get("approver_position_type") or None,
                    sla_hours=row.get("sla_hours", 48),
                    allow_auto_approve=bool(row.get("allow_auto_approve", 1)),
                    condition_expr=row.get("condition_expr") or None,
                )
            )
    return stages


def get_stage(stage_id: str) -> Optional[WorkflowStage]:
    """获取单个阶段"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM workflow_stage WHERE id = ?", (stage_id,)
        )
        row = cur.fetchone()
        if not row:
            return None
        return WorkflowStage(
            id=row["id"],
            template_id=row["template_id"],
            stage_order=row["stage_order"],
            stage_name=row["stage_name"],
            approver_role=row["approver_role"],
            approver_position_type=row.get("approver_position_type") or None,
            sla_hours=row.get("sla_hours", 48),
            allow_auto_approve=bool(row.get("allow_auto_approve", 1)),
            condition_expr=row.get("condition_expr") or None,
        )


def update_stage(
    stage_id: str,
    *,
    stage_name: Optional[str] = None,
    approver_role: Optional[str] = None,
    approver_position_type: Optional[str] = None,
    sla_hours: Optional[int] = None,
    allow_auto_approve: Optional[bool] = None,
    condition_expr: Optional[str] = None,
) -> None:
    """更新阶段字段"""
    updates: list[str] = []
    params: list[Any] = []
    if stage_name is not None:
        updates.append("stage_name = ?")
        params.append(stage_name)
    if approver_role is not None:
        updates.append("approver_role = ?")
        params.append(approver_role)
    if approver_position_type is not None:
        updates.append("approver_position_type = ?")
        params.append(approver_position_type)
    if sla_hours is not None:
        updates.append("sla_hours = ?")
        params.append(sla_hours)
    if allow_auto_approve is not None:
        updates.append("allow_auto_approve = ?")
        params.append(1 if allow_auto_approve else 0)
    if condition_expr is not None:
        updates.append("condition_expr = ?")
        params.append(condition_expr)
    if not updates:
        return
    params.append(stage_id)
    with db_conn() as conn:
        conn.execute(
            f"UPDATE workflow_stage SET {', '.join(updates)} WHERE id = ?",
            tuple(params),
        )


def delete_stage(stage_id: str) -> None:
    """删除单个阶段"""
    with db_conn() as conn:
        conn.execute("DELETE FROM workflow_stage WHERE id = ?", (stage_id,))


# ============================================================
# 核心入口：resolve_flow_for_case
# ============================================================

def _get_case_project_id(case_id: str) -> Optional[str]:
    """从 case_id 拿到 project_id（通过 case → run → project_version → project）"""
    with db_conn() as conn:
        cur = conn.execute(
            """
            SELECT pv.project_id AS project_id
            FROM diagnostic_case dc
            JOIN diagnostic_run dr ON dr.id = dc.run_id
            JOIN project_version pv ON pv.id = dr.project_version_id
            WHERE dc.id = ?
            """,
            (case_id,),
        )
        row = cur.fetchone()
        return row["project_id"] if row else None


def _get_case_flow_type(case_id: str) -> str:
    """从 case 拿 flow_type（如有），否则返回 'C'"""
    with db_conn() as conn:
        cur = conn.execute(
            """
            SELECT dc.case_code, w.flow_type
            FROM diagnostic_case dc
            LEFT JOIN workflow_instance w ON w.case_id = dc.id
            WHERE dc.id = ?
            ORDER BY w.created_at DESC LIMIT 1
            """,
            (case_id,),
        )
        row = cur.fetchone()
        if not row:
            return "C"
        flow = row.get("flow_type")
        if flow:
            return flow
        # 从 case_code 前缀推断（C/A/B）
        code = row.get("case_code") or ""
        if code.startswith("A_") or code.startswith("A-"):
            return "A"
        if code.startswith("B_") or code.startswith("B-"):
            return "B"
        return "C"


def resolve_flow_for_case(case_id: str) -> ResolvedFlow:
    """根据 case 解析审批流（核心 P0-3 入口）

    解析顺序（三级兜底）：
    1. 项目级 default 模板（workflow_template WHERE project_id = ? AND is_default=1）
    2. 全局 default 模板（workflow_template WHERE project_id IS NULL AND is_default=1）
    3. 硬编码兜底：返回单阶段（flow_type → approver_role 映射）

    Returns:
        ResolvedFlow 包含 template_id、stages、source 等
    """
    project_id = _get_case_project_id(case_id)
    flow_type = _get_case_flow_type(case_id)

    # 1) 项目级 default
    if project_id:
        tpl = get_project_default_template(project_id, flow_type)
        if tpl:
            stages = list_stages(tpl["id"])
            if stages:
                return ResolvedFlow(
                    template_id=tpl["id"],
                    template_code=tpl["code"],
                    flow_type=flow_type,
                    project_id=project_id,
                    is_project_specific=True,
                    stages=stages,
                    source="project",
                    description=tpl.get("description") or "",
                )

    # 2) 全局 default
    tpl = get_global_default_template(flow_type)
    if tpl:
        stages = list_stages(tpl["id"])
        if stages:
            return ResolvedFlow(
                template_id=tpl["id"],
                template_code=tpl["code"],
                flow_type=flow_type,
                project_id=project_id,
                is_project_specific=False,
                stages=stages,
                source="global",
                description=tpl.get("description") or "",
            )

    # 3) 硬编码兜底
    return _hardcoded_fallback(flow_type)


def _hardcoded_fallback(flow_type: str) -> ResolvedFlow:
    """硬编码兜底（与 workflow_engine.APPROVAL_FLOWS 一致）"""
    from services.workflow_engine import APPROVAL_FLOWS
    flow = APPROVAL_FLOWS.get(flow_type) or APPROVAL_FLOWS["C"]
    stage = WorkflowStage(
        id="",
        template_id="",
        stage_order=1,
        stage_name=f"{flow_type} 审批（兜底）",
        approver_role=flow.approver_role,
        sla_hours=flow.sla_hours,
        allow_auto_approve=flow.allow_auto_approve,
    )
    return ResolvedFlow(
        template_id="",
        template_code=f"APPROVAL_FLOWS_{flow_type}",
        flow_type=flow_type,
        project_id=None,
        is_project_specific=False,
        stages=[stage],
        source="hardcoded",
        description="APPROVAL_FLOWS 硬编码兜底",
    )


# ============================================================
# 解析每个阶段的具体审批人
# ============================================================

def resolve_approvers_for_flow(
    case_id: str,
    flow: Optional[ResolvedFlow] = None,
) -> list[dict[str, Any]]:
    """对每个 stage 解析出具体审批人

    Returns:
        List of {stage_order, stage_name, approver_role, person_id, person_name, source}
    """
    if flow is None:
        flow = resolve_flow_for_case(case_id)

    if not flow.stages:
        return []

    # 取得 case 关联的 workflow_id（用于 approver_resolver 链）
    workflow_id: Optional[str] = None
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT id FROM workflow_instance WHERE case_id = ? ORDER BY created_at DESC LIMIT 1",
            (case_id,),
        )
        row = cur.fetchone()
        if row:
            workflow_id = row["id"]

    results: list[dict[str, Any]] = []
    for stage in flow.stages:
        approver = _resolve_approver_for_stage(
            workflow_id=workflow_id,
            stage=stage,
            flow_type=flow.flow_type,
        )
        results.append({
            "stage_order": stage.stage_order,
            "stage_name": stage.stage_name,
            "approver_role": stage.approver_role,
            "approver_position_type": stage.approver_position_type,
            "person_id": approver.get("person_id") if approver else None,
            "person_name": approver.get("name") if approver else None,
            "sla_hours": stage.sla_hours,
            "allow_auto_approve": stage.allow_auto_approve,
            "condition_expr": stage.condition_expr,
            "source": approver.get("source", "none") if approver else "none",
        })
    return results


def _resolve_approver_for_stage(
    workflow_id: Optional[str],
    stage: WorkflowStage,
    flow_type: str,
) -> Optional[dict[str, Any]]:
    """解析单个 stage 的审批人

    优先级：
    1. approver_resolver.resolve_approver_for_workflow（取其 role 与 stage.approver_role 匹配）
    2. 直接用 approver_resolver 按 stage.approver_position_type 找
    3. 降级返回 None（让调用方使用 role 占位）
    """
    try:
        from services.approver_resolver import (
            resolve_approver_for_workflow,
            _find_approver_in_org,
        )
        # 1. 复用 workflow 解析（适合和主审批人一致的情况）
        if workflow_id:
            approver = resolve_approver_for_workflow(workflow_id, flow_type=flow_type)
            if approver.person_id and approver.source in ("resolved", "fallback"):
                return {
                    "person_id": approver.person_id,
                    "name": approver.name,
                    "source": approver.source,
                }

        # 2. 按 position_type 直接查
        if stage.approver_position_type:
            # 简单取第一个匹配的人员
            with db_conn() as conn:
                cur = conn.execute(
                    """
                    SELECT id, name, position_type, business_line
                    FROM person
                    WHERE position_type = ? AND status = 'ACTIVE'
                    LIMIT 1
                    """,
                    (stage.approver_position_type,),
                )
                row = cur.fetchone()
                if row:
                    return {
                        "person_id": row["id"],
                        "name": row.get("name"),
                        "source": "position_type_direct",
                    }
    except Exception as e:
        logger.warning(f"解析 stage 审批人失败 (order={stage.stage_order}): {e}")
    return None


__all__ = [
    "WorkflowStage",
    "ResolvedFlow",
    # 模板 CRUD
    "create_template",
    "list_templates",
    "get_template",
    "get_default_template",
    "get_project_default_template",
    "get_global_default_template",
    "get_template_by_code",
    "update_template",
    "delete_template",
    # 阶段 CRUD
    "add_stage",
    "list_stages",
    "get_stage",
    "update_stage",
    "delete_stage",
    # 解析
    "resolve_flow_for_case",
    "resolve_approvers_for_flow",
]
