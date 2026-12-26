"""规则 API - 规则集 / 版本 / 影子运行 / 变更提案

架构师方案 11.1：规则：新建版本、模拟、变更提案
B3 阶段（2026-07-25 招待费聚焦）：规则纯数据库化后，治理中心 UI 可直接 CRUD 规则版本
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, Optional

import yaml
from fastapi import APIRouter, Depends, HTTPException, status
from loguru import logger
from pydantic import BaseModel, Field

from models.database import db_conn
from services.iam import Permission, require_permission
from utils.jwt_auth import UserContext, current_user

router = APIRouter()


# ============================================================
# 请求模型
# ============================================================

class RuleVersionCreate(BaseModel):
    """B3：新建规则版本请求（ruleset_id 来自 path 参数）"""
    version: str
    dsl: str
    change_reason: str = ""


class RuleVersionUpdate(BaseModel):
    """更新规则版本（B3 阶段：治理中心 UI 编辑）"""
    version: Optional[str] = None
    dsl: Optional[str] = None
    change_reason: Optional[str] = None


class RuleSimulateRequest(BaseModel):
    subject_ids: list[str]
    period: str = "2026-07"


class RuleChangeProposalCreate(BaseModel):
    rule_id: str
    proposed_dsl: str
    evidence: str = ""
    expected_impact: str = ""


class RuleListResponse(BaseModel):
    """规则版本列表响应（带分页）"""
    items: list[dict[str, Any]]
    total: int
    page: int = 1
    page_size: int = 50


# ============================================================
# 端点
# ============================================================

@router.get("", summary="查询规则集列表")
async def list_rules(
    layer: Optional[str] = None,
    domain: Optional[str] = None,
    user: UserContext = Depends(current_user),
):
    """查询规则集列表（rule_set 表）

    Args:
        layer: 按层级过滤（L1/L2/L3/L4）
        domain: 按域过滤（D1/D2/D4/D5/D2.ENT）
    """
    with db_conn() as conn:
        sql = "SELECT * FROM rule_set WHERE 1=1"
        params: list[Any] = []
        if layer:
            sql += " AND layer = ?"
            params.append(layer)
        if domain:
            sql += " AND (domain = ? OR domain LIKE ?)"
            params.extend([domain, f"{domain}.%"])
        sql += " ORDER BY layer, code"
        cur = conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]


@router.get("/rule-versions", summary="查询所有规则版本（带过滤）")
async def list_all_rule_versions(
    ruleset_id: Optional[str] = None,
    approval_status: Optional[str] = None,
    page: int = 1,
    page_size: int = 50,
    user: UserContext = Depends(current_user),
):
    """查询所有规则版本（治理中心视图使用）

    Args:
        ruleset_id: 按规则集过滤
        approval_status: 按审批状态过滤（DRAFT/APPROVED/ACTIVE/RETIRED）
        page: 页码（1-based）
        page_size: 每页条数
    """
    if page < 1:
        page = 1
    if page_size < 1 or page_size > 200:
        page_size = 50
    offset = (page - 1) * page_size

    with db_conn() as conn:
        # 查询总数
        count_sql = "SELECT COUNT(*) AS c FROM rule_version WHERE 1=1"
        count_params: list[Any] = []
        if ruleset_id:
            count_sql += " AND ruleset_id = ?"
            count_params.append(ruleset_id)
        if approval_status:
            count_sql += " AND approval_status = ?"
            count_params.append(approval_status)
        cur = conn.execute(count_sql, count_params)
        total = list(cur.fetchone().values())[0]

        # 查询数据
        list_sql = (
            "SELECT id, ruleset_id, version, effective_from, effective_to, "
            "approval_status, approved_by, approved_at, change_note, "
            "LENGTH(dsl) AS dsl_length, created_at, updated_at "
            "FROM rule_version WHERE 1=1"
        )
        list_params: list[Any] = []
        if ruleset_id:
            list_sql += " AND ruleset_id = ?"
            list_params.append(ruleset_id)
        if approval_status:
            list_sql += " AND approval_status = ?"
            list_params.append(approval_status)
        list_sql += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        list_params.extend([page_size, offset])
        cur = conn.execute(list_sql, list_params)
        items = [dict(row) for row in cur.fetchall()]

    return RuleListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/{ruleset_id}/versions", summary="查询规则集下所有版本")
async def list_rule_versions(
    ruleset_id: str,
    user: UserContext = Depends(current_user),
):
    """查询指定规则集下的所有版本（按版本倒序）"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM rule_version WHERE ruleset_id = ? ORDER BY created_at DESC",
            (ruleset_id,),
        )
        return [dict(row) for row in cur.fetchall()]


@router.get("/rulesets", summary="查询规则集 ID 列表")
async def list_rulesets(user: UserContext = Depends(current_user)):
    """查询所有规则集 ID（兼容旧接口）"""
    with db_conn() as conn:
        cur = conn.execute("SELECT id FROM rule_set ORDER BY id")
        return [row["id"] for row in cur.fetchall()]


@router.post("/rulesets/{ruleset_id}/versions", status_code=201, summary="新建规则版本")
async def create_rule_version(
    ruleset_id: str,
    req: RuleVersionCreate,
    user: UserContext = Depends(require_permission(Permission.RULE_CREATE)),
):
    """新建规则版本（DSL）

    B3 阶段：DSL 直接存储为 YAML 字符串，由治理中心 UI 编辑。
    """
    # DSL 静态校验（必须可解析为 YAML 且至少含一条 ruleId）
    try:
        docs = list(yaml.safe_load_all(req.dsl))
        has_rule = any(d and isinstance(d, dict) and d.get("ruleId") for d in docs)
    except yaml.YAMLError as e:
        raise HTTPException(status_code=400, detail=f"DSL YAML 解析失败: {e}")
    if not has_rule:
        raise HTTPException(status_code=400, detail="DSL 至少需要一条带 ruleId 的规则")

    version_id = f"rv_{uuid.uuid4().hex[:12]}"
    with db_conn() as conn:
        conn.execute("""
            INSERT INTO rule_version
            (id, ruleset_id, version, dsl, effective_from, effective_to,
             approval_status, approved_by, approved_at, change_note, created_at, updated_at)
            VALUES (?, ?, ?, ?, NULL, NULL, 'DRAFT', NULL, NULL, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """, (
            version_id, ruleset_id, req.version, req.dsl,
            req.change_reason or "新建版本",
        ))
    return {
        "version_id": version_id,
        "ruleset_id": ruleset_id,
        "version": req.version,
        "status": "DRAFT",
    }


@router.put("/rule-versions/{version_id}", summary="更新规则版本")
async def update_rule_version(
    version_id: str,
    req: RuleVersionUpdate,
    user: UserContext = Depends(require_permission(Permission.RULE_CREATE)),
):
    """更新规则版本（仅 DRAFT 状态可改）

    B3 阶段：治理中心 UI 通过此端点修改规则 DSL。
    """
    # 先查现状
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT id, ruleset_id, version, approval_status FROM rule_version WHERE id = ?",
            (version_id,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="规则版本不存在")
        if row["approval_status"] != "DRAFT":
            raise HTTPException(
                status_code=400,
                detail=f"仅 DRAFT 状态可修改，当前状态: {row['approval_status']}。如需修改请新建版本。",
            )

        # 校验 DSL
        if req.dsl is not None:
            try:
                docs = list(yaml.safe_load_all(req.dsl))
                has_rule = any(d and isinstance(d, dict) and d.get("ruleId") for d in docs)
            except yaml.YAMLError as e:
                raise HTTPException(status_code=400, detail=f"DSL YAML 解析失败: {e}")
            if not has_rule:
                raise HTTPException(status_code=400, detail="DSL 至少需要一条带 ruleId 的规则")

        # 构造更新
        sets: list[str] = []
        params: list[Any] = []
        if req.version is not None:
            sets.append("version = ?")
            params.append(req.version)
        if req.dsl is not None:
            sets.append("dsl = ?")
            params.append(req.dsl)
        if req.change_reason is not None:
            sets.append("change_note = ?")
            params.append(req.change_reason)
        if not sets:
            return {"updated": False, "message": "无字段需更新"}

        sets.append("updated_at = CURRENT_TIMESTAMP")
        params.append(version_id)
        sql = f"UPDATE rule_version SET {', '.join(sets)} WHERE id = ?"
        conn.execute(sql, params)

    return {"updated": True, "version_id": version_id}


@router.delete("/rule-versions/{version_id}", summary="删除规则版本")
async def delete_rule_version(
    version_id: str,
    user: UserContext = Depends(require_permission(Permission.RULE_CREATE)),
):
    """删除规则版本（仅 DRAFT 状态可删）"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT approval_status FROM rule_version WHERE id = ?", (version_id,)
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="规则版本不存在")
        if row["approval_status"] != "DRAFT":
            raise HTTPException(
                status_code=400,
                detail=f"仅 DRAFT 状态可删除，当前状态: {row['approval_status']}",
            )
        conn.execute("DELETE FROM rule_version WHERE id = ?", (version_id,))
    return {"deleted": True, "version_id": version_id}


@router.post("/rule-versions/{version_id}/publish", summary="发布规则版本")
async def publish_rule_version(
    version_id: str,
    user: UserContext = Depends(require_permission(Permission.RULE_CREATE)),
):
    """发布规则版本（DRAFT → APPROVED）

    后续 C 阶段会扩展为走工作流审批；当前直接发布。
    """
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT approval_status FROM rule_version WHERE id = ?", (version_id,)
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="规则版本不存在")
        if row["approval_status"] not in ("DRAFT", "APPROVED"):
            raise HTTPException(
                status_code=400,
                detail=f"当前状态 {row['approval_status']} 不允许发布",
            )
        conn.execute("""
            UPDATE rule_version
            SET approval_status = 'APPROVED',
                approved_by = ?,
                approved_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (user.user_id, version_id))
    return {"published": True, "version_id": version_id, "status": "APPROVED"}


@router.post("/rule-versions/{version_id}/retire", summary="下线规则版本")
async def retire_rule_version(
    version_id: str,
    user: UserContext = Depends(require_permission(Permission.RULE_CREATE)),
):
    """下线规则版本（APPROVED → RETIRED）"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT approval_status FROM rule_version WHERE id = ?", (version_id,)
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="规则版本不存在")
        if row["approval_status"] != "APPROVED":
            raise HTTPException(
                status_code=400,
                detail=f"仅 APPROVED 状态可下线，当前状态: {row['approval_status']}",
            )
        conn.execute("""
            UPDATE rule_version
            SET approval_status = 'RETIRED',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (version_id,))
    return {"retired": True, "version_id": version_id, "status": "RETIRED"}


@router.post("/rule-versions/{version_id}:simulate", summary="影子运行/回放")
async def simulate_rule(
    version_id: str,
    req: RuleSimulateRequest,
    user: UserContext = Depends(require_permission(Permission.RULE_SIMULATE)),
):
    """对新规则在历史对象上模拟执行，返回结果对比"""
    from services.rule_engine import load_rule_from_db, simulate_rule as sim_rule, RuleContext

    rule = load_rule_from_db(version_id)
    if not rule:
        raise HTTPException(status_code=404, detail="规则版本不存在")

    subjects = [RuleContext(subject_id=sid, period=req.period) for sid in req.subject_ids]
    results = sim_rule(rule, subjects)

    return {
        "version_id": version_id,
        "rule_id": rule.rule_id,
        "subject_count": len(subjects),
        "results": [
            {
                "subject_id": r.inputs_hash or "unknown",
                "matched": r.matched,
                "output": r.output,
            }
            for r in results
        ],
    }


@router.get("/rule-versions/{version_id}/parsed", summary="解析规则 DSL 为结构化视图")
async def get_parsed_rule(version_id: str, user: UserContext = Depends(current_user)):
    """解析规则 DSL（YAML）为结构化数据，用于前端友好展示

    返回字段：
    - meta: 规则元信息（ruleId/version/layer/effective_period）
    - scope: 适用对象（subjectType/domain/subDomain）
    - quality_gate: 数据质量门禁
    - inputs: 输入参数列表
    - decision: 决策表数组（when/output）
    - evidence_template: 证据模板（含 ${var} 占位符）
    - change_note: 变更说明
    """
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM rule_version WHERE id = ?",
            (version_id,),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="规则版本不存在")

    version = dict(row)
    dsl_text = version.get("dsl", "")

    # YAML 可能包含多个 --- 分隔的文档（v4.20 主规则 + 子规则 PERF_GROUP/FEE_GROUP）
    documents: list[dict[str, Any]] = []
    parse_error: Optional[str] = None
    try:
        for doc in yaml.safe_load_all(dsl_text):
            if doc:
                documents.append(doc)
    except yaml.YAMLError as e:
        parse_error = str(e)
        logger.warning(f"规则 DSL 解析失败 {version_id}: {e}")

    # 抽取主规则（第一个有 ruleId 的文档）
    main_doc = next((d for d in documents if isinstance(d, dict) and d.get("ruleId")), documents[0] if documents else {})

    def _safe_get(d: dict, key: str, default=None):
        v = d.get(key) if isinstance(d, dict) else None
        return v if v is not None else default

    return {
        "version_id": version_id,
        "rule_id": _safe_get(main_doc, "ruleId"),
        "version_label": _safe_get(main_doc, "version"),
        "layer": _safe_get(main_doc, "layer"),
        "scope": _safe_get(main_doc, "scope", {}),
        "quality_gate": _safe_get(main_doc, "qualityGate", {}),
        "inputs": _safe_get(main_doc, "inputs", []),
        "decision": _safe_get(main_doc, "decision", []),
        "evidence_template": _safe_get(main_doc, "evidenceTemplate"),
        "effective_period": _safe_get(main_doc, "effectivePeriod", {}),
        "change_note": _safe_get(main_doc, "changeNote", ""),
        "sub_rules": [
            {
                "rule_id": d.get("ruleId"),
                "version": d.get("version"),
                "description": d.get("description") or d.get("ruleId", ""),
            }
            for d in documents[1:]
            if isinstance(d, dict) and d.get("ruleId")
        ],
        "raw_dsl": dsl_text,
        "parse_error": parse_error,
    }


@router.post("/rule-change-proposals", status_code=201, summary="规则变更提案")
async def create_rule_change_proposal(
    req: RuleChangeProposalCreate,
    user: UserContext = Depends(require_permission(Permission.RULE_CREATE)),
):
    """Agent/人提出规则优化（不直接生效，需人审发布）"""
    proposal_id = f"rcp_{uuid.uuid4().hex[:12]}"
    try:
        with db_conn() as conn:
            conn.execute("""
                INSERT INTO rule_change_proposal
                (id, rule_id, proposed_dsl, evidence, expected_impact, status, proposed_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                proposal_id, req.rule_id, req.proposed_dsl, req.evidence,
                req.expected_impact, "PENDING", user.user_id,
                datetime.now().isoformat(),
            ))
    except Exception as e:
        logger.warning(f"创建规则变更提案失败: {e}")

    # 发布事件
    try:
        from services.event_bus import publish_event
        publish_event(
            "RuleChangeProposed",
            proposal_id=proposal_id,
            rule_id=req.rule_id,
            proposed_by=user.user_id,
        )
    except Exception:
        pass

    return {"proposal_id": proposal_id, "status": "PENDING"}


__all__ = ["router"]
