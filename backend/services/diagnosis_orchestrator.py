"""确定性诊断编排器（P0 修复：诊断编排 Gap）

背景
----
v2 重构后 `agents/graph.run_diagnostic` 被重定向到 `DiagnosticSystemAgent`（AI 顾问），
导致 live run 只产出 AI 草稿、不生成确定性信号/诊断卡，演示数据只能来自 `seed.py`。

本模块把"编排"从 AI Agent 中剥离，作为**确定性流水线控制器**（纯服务，非 Agent）：

    snapshot → rules → build → ai_enrich[可降级] → workflow

- 确定性优先：信号/诊断卡由规则引擎 + 指标快照计算生成，可复算可回放。
- AI 仅作为可选增强（第 4 阶段）：LLM 不可用时跳过，不影响主链路。
- 项目指标差异通过 `project_version.ten_field_spec.metric_scope` 配置（见 §3.1），不改表。

调用约定
--------
`agents/graph.run_diagnostic` 现改为薄包装，用 `asyncio.to_thread` 调本模块，
保持 `runs.py` 的 await 语义不变。
"""
from __future__ import annotations

import asyncio
import json
import uuid
from collections import defaultdict
from datetime import datetime
from time import perf_counter
from typing import Any, Optional

from loguru import logger

from models.database import db_conn
from services import rule_engine
from services.snapshot_service import create_org_snapshot
from services.workflow_engine import create_workflow
from models.schemas import WorkflowState

# 灯色严重度（绿<黄<红<黑）
_COLOR_PRIORITY = {"BLACK": 4, "RED": 3, "YELLOW": 2, "GREEN": 1, None: 0}
# 信号默认严重度/分类映射
_RESPONSE_LEVEL = {"BLACK": "P0", "RED": "P1", "YELLOW": "P2", "GREEN": "P3"}
_CLASSIFICATION = {"BLACK": "SEVERE", "RED": "RISK", "YELLOW": "WATCH", "GREEN": "NORMAL"}


# ============================================================
# 上下文加载
# ============================================================

def _load_project_context(project_version_id: str) -> dict[str, Any]:
    """加载项目版本 + 解析 ten_field_spec（含 metric_scope）"""
    with db_conn() as conn:
        cur = conn.execute(
            """SELECT pv.*, p.domain_scope FROM project_version pv
               LEFT JOIN diagnostic_project p ON p.id = pv.project_id WHERE pv.id = ?""", (project_version_id,)
        )
        row = cur.fetchone()
        if not row:
            raise ValueError(f"project_version {project_version_id} 不存在")
        pv = dict(row)
    spec: dict[str, Any] = {}
    raw = pv.get("ten_field_spec")
    if isinstance(raw, str):
        try:
            spec = json.loads(raw)
        except Exception:
            spec = {}
    elif isinstance(raw, dict):
        spec = raw
    pv["spec"] = spec
    # 项目级指标白名单（§3.1）：ten_field_spec.metric_scope（域代码或 metric_code 列表）
    metric_scope = spec.get("metric_scope") or []
    if isinstance(metric_scope, str):
        metric_scope = [t.strip().upper() for t in metric_scope.replace(";", ",").split(",") if t.strip()]
    pv["metric_scope"] = metric_scope or []
    return pv


# ============================================================
# 对象解析
# ============================================================

def _resolve_subjects(conn, project_version_id, scope_id):
    if scope_id:
        return conn.execute(
            """SELECT s.id, s.subject_type FROM subject_scope ss
               JOIN subject s ON s.org_id = ss.selector AND s.subject_type = ss.org_level
               WHERE ss.id = ? AND ss.project_version_id = ? ORDER BY s.id""",
            (scope_id, project_version_id),
        ).fetchall()
    return conn.execute(
        """SELECT id, subject_type FROM subject
           WHERE EXISTS (SELECT 1 FROM metric_snapshot WHERE subject_id = subject.id)
              OR NOT EXISTS (SELECT 1 FROM metric_snapshot WHERE subject_id IS NOT NULL)
           ORDER BY id"""
    ).fetchall()


def _load_metric_inputs(conn, period, subjects, metric_scope):
    snapshots = defaultdict(dict)
    for offset in range(0, len(subjects), 500):
        ids = [row["id"] for row in subjects[offset:offset + 500]]
        placeholders = ", ".join(["?"] * len(ids))
        rows = conn.execute(
            f"""SELECT ms.*, md.metric_code, md.domain FROM metric_snapshot ms
                LEFT JOIN metric_definition md ON md.id = ms.metric_id
                WHERE ms.period = ? AND ms.subject_id IN ({placeholders})
                ORDER BY ms.created_at DESC, ms.id DESC""",
            (period, *ids),
        ).fetchall()
        for row in rows:
            code = row["metric_code"] or row["metric_id"].removeprefix("M_")
            domain = (row["domain"] or code).split("_", 1)[0]
            if metric_scope and domain not in metric_scope and code not in metric_scope and row["domain"] not in metric_scope:
                continue
            snapshots[row["subject_id"]].setdefault(code, row)
    return snapshots


_LINEAGE_INPUTS = {
    "perf_group": "perfGroup", "fee_group": "feeGroup", "perf_percentile": "perfPercentile",
    "fee_rate": "feeRate", "business_line": "businessLine",
}


def _gather_inputs(snapshots):
    inputs = {}
    for code, snapshot in snapshots.items():
        if snapshot["value"] is not None:
            inputs[code] = snapshot["value"]
        lineage = json.loads(snapshot["lineage"] or "{}")
        for key, value in lineage.items():
            if value is not None:
                inputs.setdefault(_LINEAGE_INPUTS.get(key, key), value)
    return inputs


def _configured_domains(project, rules):
    metric_scope = project["metric_scope"]
    configured = metric_scope or (project.get("domain_scope") or "").split(",")
    domains = [entry.strip().upper().removeprefix("M_").split("_", 1)[0] for entry in configured if entry.strip()]
    if not domains:
        domains = [rule.scope["domain"] for rule in rules if rule.scope.get("domain") not in (None, "ANY")]
    return list(dict.fromkeys(domains)) or ["D2"]


def _evaluate_domain(conn, run_id, period, subject, domain, inputs, rules, org_snapshot_id):
    context_inputs = {**inputs, "domain": domain, "subjectType": subject["subject_type"]}
    candidates = []
    for rule in rules:
        ctx = rule_engine.RuleContext(
            subject_id=subject["id"], period=period, inputs=context_inputs,
            run_id=run_id, org_snapshot_id=org_snapshot_id, completeness=float(bool(inputs)),
        )
        if not rule_engine._is_rule_applicable(rule, ctx):
            continue
        result = rule_engine.evaluate_rule(rule, ctx)
        execution_id = rule_engine.persist_execution(result, ctx, rule, conn)
        if result.matched:
            candidates.append((result, execution_id))

    if not candidates:
        return rule_engine.RuleResult(rule_id="NONE", rule_version="0", matched=False,
                                      output={"color": "GREEN", "classification": "NORMAL"}), None
    results = [result for result, _ in candidates]
    selected = max(candidates, key=lambda item: rule_engine.COLOR_SEVERITY.get(item[0].color, 0))
    return rule_engine.combine_results_severity(results), selected[1]


def run_diagnostic(
    *,
    run_id: str,
    project_version_id: str,
    period: str,
    scope: Optional[dict[str, Any]] = None,
    org_snapshot_id: Optional[str] = None,
    user_id: Optional[str] = None,
    trace_id: Optional[str] = None,
    ai_enrich: bool = False,
) -> dict[str, Any]:
    """确定性诊断编排（同步）。

    返回与 `agents/graph.run_diagnostic` 兼容的 dict。
    """
    started = perf_counter()
    project = _load_project_context(project_version_id)
    project_id = project["project_id"]
    rules = rule_engine.load_rules_by_project(project_id)
    if not rules:
        raise ValueError("项目没有可执行规则")
    domains = _configured_domains(project, rules)

    prepared = perf_counter()
    with db_conn() as conn:
        subjects = _resolve_subjects(conn, project_version_id, (scope or {}).get("scope_id"))
        if not org_snapshot_id:
            org_snapshot_id = create_org_snapshot(
                period, description=f"诊断运行 {run_id}", subjects=subjects, connection=conn,
            )
        snapshots = _load_metric_inputs(conn, period, subjects, project["metric_scope"])
        inputs_loaded = perf_counter()
        conn.execute("UPDATE diagnostic_run SET org_snapshot_id = ? WHERE id = ?", (org_snapshot_id, run_id))
        for subject in subjects:
            _write_subject_result(conn, run_id, period, subject, domains, rules, snapshots[subject["id"]], org_snapshot_id)

    logger.info(
        "诊断运行 {} 对象={} 域={} 准备={:.3f}s 读取输入={:.3f}s 规则与写入={:.3f}s",
        run_id, len(subjects), len(domains), prepared - started,
        inputs_loaded - prepared, perf_counter() - inputs_loaded,
    )
    warnings = []
    if ai_enrich:
        try:
            _ai_enrich(run_id, [subject["id"] for subject in subjects], warnings)
        except Exception as exc:
            warnings.append(str(exc))
            logger.warning(f"AI 增强跳过 run={run_id}: {exc}")

    outputs = {"case_count": len(subjects), "signal_count": len(subjects) * len(domains)}
    if not subjects:
        outputs["reason"] = "指定范围没有诊断对象"
    return {"run_id": run_id, "outputs": outputs, "errors": [], "warnings": warnings,
            "gate_passed": None, "finished": True}


def _write_subject_result(conn, run_id, period, subject, domains, rules, snapshots, org_snapshot_id):
    subject_id = subject["id"]
    snapshot_ids = [row["id"] for row in snapshots.values()]
    results = []
    for domain in domains:
        domain_snapshots = {
            code: row for code, row in snapshots.items()
            if (row["domain"] or code).split("_", 1)[0] == domain
        }
        domain_inputs = _gather_inputs(domain_snapshots)
        result, execution_id = _evaluate_domain(conn, run_id, period, subject, domain, domain_inputs, rules, org_snapshot_id)
        _write_signal(conn, run_id, subject_id, domain, result,
                      next((row["id"] for row in domain_snapshots.values()), None), execution_id)
        results.append(result)
    case_id = f"case_{uuid.uuid4().hex}"
    overall = rule_engine.combine_results_severity(results)
    _write_case(conn, run_id, subject_id, subject["subject_type"], case_id, overall, snapshot_ids)
    create_workflow(case_id=case_id, flow_type="C", initial_state=WorkflowState.DIAGNOSED, connection=conn)


def _write_signal(conn, run_id, subject_id, domain, result, snapshot_id, execution_id):
    color = result.color or "GREEN"
    sig_id = f"sig_{uuid.uuid4().hex}"
    conn.execute(
        """
        INSERT INTO diagnostic_signal
        (id, run_id, subject_id, domain, `level`, color, severity, classification,
         response_level, metric_snapshot_id, rule_execution_id, evidence)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            sig_id, run_id, subject_id, domain, color, color,
            str(_COLOR_PRIORITY.get(color, 0)),
            result.classification or _CLASSIFICATION.get(color, "NORMAL"),
            result.response_level or _RESPONSE_LEVEL.get(color, "P3"),
            snapshot_id, execution_id,
            json.dumps(result.evidence, ensure_ascii=False, default=str),
        ),
    )


def _write_case(conn, run_id, subject_id, subject_type, case_id, result, snapshot_ids):
    now = datetime.now().isoformat()
    color = result.color or "GREEN"
    conn.execute(
        """
        INSERT INTO diagnostic_case
        (id, run_id, subject_id, subject_type, case_code, overall_color,
         classification, response_level, workflow_state, status, created_at, input_snapshot_ids)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'DIAGNOSED', 'DRAFT', ?, ?)
        """,
        (
            case_id, run_id, subject_id, subject_type or "PERSON",
            f"{subject_id[-10:]}-{color[0]}", color,
            result.classification or _CLASSIFICATION.get(color, "NORMAL"),
            result.response_level or _RESPONSE_LEVEL.get(color, "P3"),
            now, json.dumps(snapshot_ids),
        ),
    )


def _ai_enrich(run_id: str, subject_ids: list[str], errors: list[str]):
    """可选 AI 增强：调用 DiagnosticSystemAgent 生成叙述草稿（可降级）。

    注意：run 上下文无用户 intent，这里仅做"批量叙述"增强示例，
    失败不影响已写入的确定性信号/诊断卡。
    """
    from agents.registry import registry
    agent = registry.get("diagnostic_system")
    if not agent:
        errors.append("ai_enrich: agent_not_registered")
        return
    # 仅对风险对象生成叙述（控制成本）
    risk_subjects = subject_ids[:3]
    for sid in risk_subjects:
        try:
            agent.execute(__import__("agents.base", fromlist=["AgentContext"]).AgentContext(
                run_id=run_id, project_version_id="", period="", scope={},
                subject_id=sid, user_id=None, inputs={"intent": "report_narrate"},
            ))
        except Exception as e:  # noqa: BLE001
            errors.append(f"ai_enrich: {e}")


async def run_diagnostic_async(**kwargs) -> dict[str, Any]:
    """异步包装：把同步编排器放到线程池，保持 runs.py 的 await 语义。"""
    return await asyncio.to_thread(run_diagnostic, **kwargs)


__all__ = ["run_diagnostic", "run_diagnostic_async"]
