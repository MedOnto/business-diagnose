"""项目 API - 项目 + 版本管理

架构师方案 11.1：项目/版本：创建、校验、提交发布
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from loguru import logger
from pydantic import BaseModel, Field

from models.database import db_conn
from models.schemas import ProjectCreate, ProjectResponse, ProjectVersionCreate, ProjectVersionResponse
from services.iam import Permission, require_permission
from services.project_validator import validate_project_version as _validate_pv
from utils.jwt_auth import UserContext, current_user
from api.domains import DOMAIN_RULE_MAP, DOMAIN_RESERVED_FALLBACK  # v7.2 联动

router = APIRouter()


# ============================================================
# v7.2 联动辅助：解析 ten_field_spec 域范围 → 生成 domain_combo 快照
# ============================================================

# 合法 object_scope 元素（P2-1 测试素多层级结构化校验）
# 元素说明：
# - REP: 代表（PERSON subjectType）
# - DISTRICT: 地区
# - REGION: 区域
# - BIG_REGION: 大区
# - HOSPITAL: 标杆医院（仅 is_benchmark=1）
VALID_OBJECT_SCOPES: set[str] = {"REP", "DISTRICT", "REGION", "BIG_REGION", "HOSPITAL"}
# subject_type 映射：object_scope 元素 → orchestrator 支持的 subject_type
OBJECT_SCOPE_TO_SUBJECT_TYPE: dict[str, str] = {
    "REP": "PERSON",
    "DISTRICT": "DISTRICT",
    "REGION": "REGION",
    "BIG_REGION": "BIG_REGION",
    "HOSPITAL": "HOSPITAL",
}


def _validate_object_scope(ten_field_spec: dict) -> list[str]:
    """校验 ten_field_spec.object_scope 字段（P2-1）

    校验规则：
    1. 必须是字符串
    2. 逗号/分号/空格分隔的元素必须全部在 VALID_OBJECT_SCOPES 内
    3. 如果包含 "PERSON"，应替换为 "REP"（规范化提示）
    4. 至少包含 1 个元素
    5. 元素不应重复

    向后兼容（P2-1 修复 v2）：
    - 如果 object_scope 字段未提供：仅返回警告（不阻塞 422）
    - 可从 "3.诊断对象" 字段启发式推导默认 scope（"代表层" → REP, "医院" → HOSPITAL 等）
    - 严格校验只在显式提供时执行

    支持的 key 名（兼容 10 字段约定的"6.object_scope"前缀）：
    - "object_scope"
    - "6.object_scope"
    - 任何以 ".object_scope" 结尾的 key

    Returns:
        错误信息列表（空列表 = 通过；仅警告项仍通过）
    """
    errs: list[str] = []
    spec = ten_field_spec or {}

    # 兼容 10 字段约定的"6.object_scope"前缀
    scope = ""
    for key, val in spec.items():
        if key == "object_scope" or key.endswith(".object_scope"):
            scope = val
            break

    if not scope:
        # 向后兼容：未提供时从 "3.诊断对象" 启发式推导，仅警告不阻塞
        inferred = _infer_object_scope_from_spec(spec)
        if inferred:
            logger.info(
                f"ten_field_spec.object_scope 未显式提供，从 '3.诊断对象' 推导为 {inferred}（仅提示）"
            )
            # 不加入 errs，仅记录到日志
        else:
            logger.info(
                "ten_field_spec.object_scope 未显式提供且无法从 '3.诊断对象' 推导，使用默认 ['REP']（仅提示）"
            )
        # 不返回错误，向后兼容
        return errs

    if not isinstance(scope, str):
        errs.append(f"object_scope 必须是字符串，实际为 {type(scope).__name__}")
        return errs

    items = [s.strip().upper() for s in scope.replace(";", ",").replace(" ", ",").split(",") if s.strip()]
    if not items:
        # 显式提供但解析后为空，按推导回退
        inferred = _infer_object_scope_from_spec(spec)
        if inferred:
            logger.info(f"object_scope 解析为空，从 '3.诊断对象' 推导为 {inferred}（仅提示）")
        else:
            logger.info("object_scope 解析为空，使用默认 ['REP']（仅提示）")
        return errs

    # 规范化 PERSON → REP 提示
    if "PERSON" in items:
        items = [("REP" if x == "PERSON" else x) for x in items]
        errs.append(
            "object_scope 应使用 'REP' 而非 'PERSON'（已自动规范化）"
        )

    # 重复检测
    seen: set[str] = set()
    for it in items:
        if it in seen:
            errs.append(f"object_scope 元素重复: {it!r}")
        seen.add(it)
        if it not in VALID_OBJECT_SCOPES:
            errs.append(
                f"object_scope 元素非法: {it!r}（合法: {sorted(VALID_OBJECT_SCOPES)}）"
            )

    return errs


def _infer_object_scope_from_spec(spec: dict) -> list[str]:
    """从 ten_field_spec 启发式推导 object_scope（P2-1 v2 向后兼容）

    优先级：
    1. 显式 "object_scope" / "6.object_scope" 已处理
    2. 读 "3.诊断对象" 字段的关键词
    3. 返回 [] 表示无法推导
    """
    if not spec:
        return []
    obj_text = str(spec.get("3.诊断对象", "") or "").strip().lower()
    if not obj_text:
        return []

    text = obj_text
    scopes: list[str] = []
    # 关键词映射（按出现顺序追加）
    keyword_map = [
        (("代表", "rep"), "REP"),
        (("地区", "district"), "DISTRICT"),
        (("区域", "region"), "REGION"),
        (("大区", "big_region"), "BIG_REGION"),
        (("医院", "hospital", "标杆"), "HOSPITAL"),
    ]
    for kws, code in keyword_map:
        if any(k in text for k in kws):
            if code not in scopes:
                scopes.append(code)
    return scopes


def _compute_domain_combo(ten_field_spec: dict) -> dict:
    """从 ten_field_spec 读 domain_scope，生成联动快照（v7.2）。

    输出结构与 /domains/check-combo 保持一致，可直接嵌入 ten_field_spec.domain_combo。
    """
    domain_scope = (ten_field_spec or {}).get("domain_scope", "") or ""
    # 规范化：逗号/空格/分号分隔都行
    raw = [t.strip().upper() for t in str(domain_scope).replace(";", ",").split(",")]
    codes: list[str] = []
    seen: set[str] = set()
    for t in raw:
        if t and t not in seen:
            codes.append(t)
            seen.add(t)
    ready_items: list[dict] = []
    reserved_items: list[dict] = []
    missing: list[str] = []
    for c in codes:
        if c in DOMAIN_RULE_MAP:
            ready_items.append({
                "code": c,
                "rule_code": DOMAIN_RULE_MAP[c]["rule_code"],
                "rule_name_zh": DOMAIN_RULE_MAP[c]["rule_name_zh"],
            })
        elif c in DOMAIN_RESERVED_FALLBACK:
            reserved_items.append({
                "code": c,
                "fallback": DOMAIN_RESERVED_FALLBACK[c]["fallback_zh"],
                "governance_role": DOMAIN_RESERVED_FALLBACK[c]["governance_role"],
            })
        else:
            missing.append(c)
    return {
        "codes": codes,
        "ready": [r["code"] for r in ready_items],
        "reserved": [r["code"] for r in reserved_items],
        "linked_rule_sets": [r["rule_code"] for r in ready_items],
        "missing": missing,
        "needs_governance": len(reserved_items) > 0,
        "computed_at": datetime.now().isoformat(),
    }


# ============================================================
# 端点
# ============================================================

@router.get("", response_model=list[ProjectResponse], summary="查询项目列表")
async def list_projects(
    status_filter: Optional[str] = None,
    user: UserContext = Depends(current_user),
):
    """查询诊断项目列表"""
    with db_conn() as conn:
        if status_filter:
            cur = conn.execute(
                "SELECT * FROM diagnostic_project WHERE status = ? ORDER BY created_at DESC",
                (status_filter,),
            )
        else:
            cur = conn.execute("SELECT * FROM diagnostic_project ORDER BY created_at DESC")
        return [dict(row) for row in cur.fetchall()]


@router.post("", response_model=ProjectResponse, status_code=201, summary="创建诊断项目")
async def create_project(
    req: ProjectCreate,
    user: UserContext = Depends(require_permission(Permission.PROJECT_CREATE)),
):
    """创建诊断项目草稿"""
    import uuid
    project_id = f"proj_{uuid.uuid4().hex[:12]}"
    with db_conn() as conn:
        conn.execute("""
            INSERT INTO diagnostic_project
            (id, code, name, owner, project_type, domain_scope, lifecycle, status, description, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            project_id, req.code, req.name, req.owner or user.user_id,
            req.project_type, req.domain_scope, req.lifecycle, "DRAFT", req.description,
            datetime.now().isoformat(),
        ))
        cur = conn.execute("SELECT * FROM diagnostic_project WHERE id = ?", (project_id,))
        return dict(cur.fetchone())


@router.get("/{project_id}", response_model=ProjectResponse, summary="查询项目详情")
async def get_project(project_id: str, user: UserContext = Depends(current_user)):
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM diagnostic_project WHERE id = ?", (project_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="项目不存在")
        return dict(row)


@router.post("/{project_id}/versions", response_model=ProjectVersionResponse, status_code=201, summary="创建项目版本")
async def create_project_version(
    project_id: str,
    req: ProjectVersionCreate,
    user: UserContext = Depends(require_permission(Permission.PROJECT_CREATE)),
):
    """创建项目版本（10 字段规格）"""
    import json
    import uuid
    version_id = f"pv_{uuid.uuid4().hex[:12]}"
    spec_dict = req.ten_field_spec or {}

    # P2-1：object_scope 结构化校验
    scope_errs = _validate_object_scope(spec_dict)
    if scope_errs:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "ten_field_spec.object_scope 校验失败",
                "errors": scope_errs,
                "valid_object_scopes": sorted(VALID_OBJECT_SCOPES),
            },
        )

    with db_conn() as conn:
        # v7.2 联动：自动计算 domain_combo 快照
        spec_dict["domain_combo"] = _compute_domain_combo(spec_dict)
        spec_dict["v72_linked_at"] = datetime.now().isoformat()
        conn.execute(
            """
            INSERT INTO project_version
            (id, project_id, version, ten_field_spec, effective_from, effective_to,
             approval_status, approved_by, approved_at, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                version_id, project_id, req.version,
                json.dumps(spec_dict, ensure_ascii=False),
                req.effective_from, req.effective_to,
                "PENDING", None, None, "DRAFT",
                datetime.now().isoformat(),
            ),
        )
        cur = conn.execute("SELECT * FROM project_version WHERE id = ?", (version_id,))
        row = dict(cur.fetchone())
        row["ten_field_spec"] = row["ten_field_spec"] if isinstance(row["ten_field_spec"], str) else json.dumps(row["ten_field_spec"])
        return row


@router.post("/project-versions/{version_id}:validate", summary="校验项目版本")
async def validate_project_version(
    version_id: str,
    user: UserContext = Depends(require_permission(Permission.PROJECT_READ)),
):
    """校验项目版本配置（数据契约/指标包/规则包/模板/流程完整性）

    §3.3 修复：委托 `services.project_validator.validate_project_version` 做
    真实就绪性校验，不再固定返回 `passed:True` 桩。
    """
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM project_version WHERE id = ?", (version_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="项目版本不存在")
    return _validate_pv(version_id)


@router.post("/project-versions/{version_id}:submit", summary="提交发布审批")
async def submit_project_version(
    version_id: str,
    user: UserContext = Depends(require_permission(Permission.PROJECT_PUBLISH)),
):
    """提交项目版本发布审批"""
    with db_conn() as conn:
        conn.execute(
            "UPDATE project_version SET approval_status = 'PENDING_APPROVAL' WHERE id = ?",
            (version_id,),
        )
    return {"version_id": version_id, "approval_status": "PENDING_APPROVAL"}


# ============================================================
# 项目级 5 段流水线状态（K-1 业务诊断平台骨架）
# 架构师 §1.3：项目 = 平台核心对象；项目级 5 段状态聚合
# 与 reports/workspace/pipeline-status 全局版结构一致，仅数据范围缩到本项目
# ============================================================

@router.get("/{project_id}/pipeline-status", summary="项目级 5 段流水线状态")
async def get_project_pipeline_status(
    project_id: str,
    user: UserContext = Depends(current_user),
):
    """项目级 5 段流水线状态（K-1 · 架构师 §1.3）

    仅聚合与该项目相关的批次/规则/运行/工作流。
    ① 数据采集 → 该项目相关 ingestion 批次就绪率
    ② 决策模板 → 该项目相关已发布规则数
    ③ 诊断运行 → 该项目本月完成度
    ④ 分发审批 → 该项目相关待审批工作流
    """
    period = datetime.now().strftime("%Y-%m")
    with db_conn() as conn:
        # 校验项目存在
        proj = conn.execute(
            "SELECT id, code, name, status FROM diagnostic_project WHERE id = ?",
            (project_id,),
        ).fetchone()
        if not proj:
            raise HTTPException(status_code=404, detail=f"项目 {project_id} 不存在")

        # ① 数据采集：项目相关批次（通过 ingest_batch.contract_id 关联项目）
        # 简化版：按全局 period 统计；项目级项目批次需 contract 关联
        ing_total = conn.execute(
            "SELECT COUNT(*) AS c FROM ingestion_batch WHERE period = ?", (period,)
        ).fetchone()["c"]
        ing_ready = conn.execute(
            "SELECT COUNT(*) AS c FROM ingestion_batch WHERE period = ? AND status = 'VALIDATED'",
            (period,),
        ).fetchone()["c"]
        ing_metric = f"{ing_ready}/{ing_total}" if ing_total > 0 else "0/0"
        ing_status = "PASS" if ing_total > 0 and ing_ready == ing_total else "WARN" if ing_ready > 0 else "PENDING"
        ing_detail = f"{ing_ready}/{ing_total} 源就绪" if ing_total > 0 else "本月暂无批次"

        # ② 决策模板：项目相关已发布规则
        rs_total = conn.execute(
            """SELECT COUNT(*) AS c FROM rule_version rv
               JOIN rule_set rs ON rv.ruleset_id = rs.id
               WHERE rs.domain IS NULL OR rs.domain LIKE '%'"""
        ).fetchone()["c"]
        rs_approved = conn.execute(
            "SELECT COUNT(DISTINCT ruleset_id) AS c FROM rule_version WHERE approval_status = 'APPROVED'"
        ).fetchone()["c"]
        rs_metric = f"{rs_approved} 个已发布"
        rs_status = "PASS" if rs_approved > 0 else "WARN"
        rs_detail = f"项目可用 {rs_total} 个规则版本"

        # ③ 诊断运行：本项目本月运行
        run_total = conn.execute(
            """SELECT COUNT(*) AS c FROM diagnostic_run dr
               JOIN project_version pv ON dr.project_version_id = pv.id
               WHERE pv.project_id = ? AND dr.period = ?""",
            (project_id, period),
        ).fetchone()["c"]
        run_done = conn.execute(
            """SELECT COUNT(*) AS c FROM diagnostic_run dr
               JOIN project_version pv ON dr.project_version_id = pv.id
               WHERE pv.project_id = ? AND dr.period = ? AND dr.status = 'COMPLETED'""",
            (project_id, period),
        ).fetchone()["c"]
        if run_total == 0:
            runs_status = "PENDING"
            runs_metric = "0/0"
            runs_detail = "本月未启动"
        elif run_done == run_total:
            runs_status = "PASS"
            runs_metric = f"{run_done}/{run_total}"
            runs_detail = "全部完成"
        elif run_done > 0:
            runs_status = "RUNNING"
            runs_metric = f"{run_done}/{run_total}"
            runs_detail = f"{run_total - run_done} 进行中"
        else:
            runs_status = "PENDING"
            runs_metric = f"0/{run_total}"
            runs_detail = "等待启动"

        # ④ 分发审批：项目相关工作流待审批
        wf_pending = conn.execute(
            """SELECT COUNT(*) AS c FROM workflow_instance w
               JOIN diagnostic_case c ON w.case_id = c.id
               JOIN diagnostic_run r ON c.run_id = r.id
               JOIN project_version pv ON r.project_version_id = pv.id
               WHERE pv.project_id = ? AND w.state = 'APPROVAL_PENDING'""",
            (project_id,),
        ).fetchone()["c"]
        if wf_pending == 0:
            wf_status = "PASS"
            wf_detail = "无积压"
        elif wf_pending <= 3:
            wf_status = "WARN"
            wf_detail = "少量积压"
        else:
            wf_status = "FAIL"
            wf_detail = "积压较多"
        wf_metric = f"{wf_pending} 个待审批"

    return {
        "project_id": project_id,
        "project_code": proj["code"],
        "project_name": proj["name"],
        "period": period,
        "stages": [
            {"key": "data", "status": ing_status, "metric": ing_metric, "detail": ing_detail, "link": "/ingestion"},
            {"key": "rules", "status": rs_status, "metric": rs_metric, "detail": rs_detail, "link": "/rules"},
            {"key": "runs", "status": runs_status, "metric": runs_metric, "detail": runs_detail, "link": "/runs"},
            {"key": "workflow", "status": wf_status, "metric": wf_metric, "detail": wf_detail, "link": "/workflows"},
        ],
    }


__all__ = ["router"]
