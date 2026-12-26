"""工具实现层 —— 把 diagnostic_system.py 声明的 tool_names 落地为真实可调用函数

每个工具：
- 只做"取数 / 校验 / 写入"这一件事，不掺杂 LLM 逻辑
- 通过统一的 db_conn() 兼容接口访问 MySQL（与 api/*.py 一致，使用 ? 占位符）
- 返回 ToolResult，异常被吞掉且不击穿 Skill

数据修复点（相对原 skills 里的裸调用）：
- 原 skills import 的 services.metric_service.list_metrics 并不存在 → 这里直接查 metric_definition
- 原 case_explainer 查 case_evidence / case_comment / metric_value / diagnostic_case.period
  均为不存在的表/列 → 这里改查真实表（diagnostic_signal / rule_execution / rule_version /
  metric_snapshot），并按 run 关联 period
- 新增 write_case_comment 落库到真实存在的 case_comment 表（schema 中补充）
"""
from __future__ import annotations

import ast
import json
from typing import Any, Optional

from loguru import logger

from tools.registry import ToolResult, ToolSpec, registry


# ============================================================
# 取数辅助
# ============================================================

def _fetch_all(sql: str, params: tuple = ()) -> list[dict]:
    from models.database import db_conn

    with db_conn() as conn:
        cur = conn.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def _fetch_one(sql: str, params: tuple = ()) -> Optional[dict]:
    from models.database import db_conn

    with db_conn() as conn:
        cur = conn.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row else None


# ============================================================
# 领域分类常量（subject taxonomy）— 单一事实来源
# ============================================================

DOMAIN_TAXONOMY: dict[str, str] = {
    "D1_INCOME": "D1 收入健康度",
    "D2_FEE": "D2 费用健康度",
    "D3_RESOURCE": "D3 资源效能",
    "D4_BEHAVIOR": "D4 业务行为",
    "D5_DEV": "D5 客户开发",
    "D6_MGMT": "D6 客户管理",
    "D7_ACCESS": "D7 准入管理",
    "D8_MARKET": "D8 市场环境",
    "D9_CAPABILITY": "D9 能力建设",
    "D10_COLLAB": "D10 管理协同",
    "D11_COMPLIANCE": "D11 合规边界",
    "D12_STRATEGY": "D12 战略对齐",
}

SUBJECT_LEVELS: list[str] = [
    "REPRESENTATIVE", "DISTRICT_MGR", "REGION_MGR",
    "BIG_REGION_MGR", "DEPARTMENT", "HOSPITAL",
]

BIG_REGIONS: list[str] = ["华南", "华东", "华北", "西南", "华中", "东北", "西北"]

DSL_EXAMPLES: list[dict] = [
    {
        "rule_name": "D2 月费超 12000 红牌",
        "color": "RED",
        "priority": "P0",
        "condition": "metric.d2_monthly_fee > 12000",
        "scope_filter": {"big_region": ["华南"], "subject_level": "REPRESENTATIVE"},
        "description": "代表月招待费 > 12000 元 → 标红",
    },
    {
        "rule_name": "D2 连续 3 月增长率 > 20% 红牌",
        "color": "RED",
        "priority": "P1",
        "condition": "rolling(3).max(metric.d2_growth_rate) > 0.2",
        "scope_filter": {"subject_level": "REPRESENTATIVE"},
        "description": "连续 3 个月增长率 > 20% → 标红",
    },
    {
        "rule_name": "D2 月费 8000-12000 黄牌",
        "color": "YELLOW",
        "priority": "P2",
        "condition": "metric.d2_monthly_fee > 8000 and metric.d2_monthly_fee <= 12000",
        "description": "月费在 8000-12000 区间 → 标黄",
    },
]


# ============================================================
# 通用工具
# ============================================================

async def _query_project_versions(params: dict) -> ToolResult:
    """查询诊断项目及其版本列表"""
    project_id = params.get("project_id")
    try:
        if project_id:
            projects = _fetch_all(
                "SELECT * FROM diagnostic_project WHERE id = ? OR code = ?",
                (project_id, project_id),
            )
        else:
            projects = _fetch_all("SELECT * FROM diagnostic_project ORDER BY created_at DESC")
        result = []
        for p in projects:
            versions = _fetch_all(
                "SELECT id, version, approval_status, status, effective_from, effective_to "
                "FROM project_version WHERE project_id = ? ORDER BY created_at DESC",
                (p.get("id"),),
            )
            result.append({**p, "versions": versions})
        return ToolResult(ok=True, data=result)
    except Exception as e:
        logger.debug(f"query_project_versions 失败: {e}")
        return ToolResult(ok=False, error=str(e), data=[])


async def _query_subject_taxonomy(params: dict) -> ToolResult:
    """返回 12 域分类 + 主体层级 + 大区枚举（供指标/规则/策略生成参考）"""
    return ToolResult(ok=True, data={
        "domain_taxonomy": DOMAIN_TAXONOMY,
        "subject_levels": SUBJECT_LEVELS,
        "big_regions": BIG_REGIONS,
    })


async def _query_domain_taxonomy(params: dict) -> ToolResult:
    """仅返回 12 域分类（metric_advisor 的 allowed_tools 引用）"""
    return ToolResult(ok=True, data={"domain_taxonomy": DOMAIN_TAXONOMY})


# ============================================================
# metric_advisor 工具
# ============================================================

async def _query_metric_list(params: dict) -> ToolResult:
    """查询当前项目版本的指标定义（修正：原 skills import 的 list_metrics 不存在）"""
    project_version_id = params.get("project_version_id") or ""
    try:
        if project_version_id:
            rows = _fetch_all(
                "SELECT id, metric_code, name, domain, expression, grain, unit, owner, "
                "version, description FROM metric_definition WHERE version = ? "
                "ORDER BY created_at DESC",
                (project_version_id,),
            )
        else:
            rows = _fetch_all(
                "SELECT id, metric_code, name, domain, expression, grain, unit, owner, "
                "version, description FROM metric_definition ORDER BY created_at DESC LIMIT 200",
            )
        return ToolResult(ok=True, data=rows)
    except Exception as e:
        logger.debug(f"query_metric_list 失败: {e}")
        return ToolResult(ok=False, error=str(e), data=[])


async def _query_existing_metric(params: dict) -> ToolResult:
    """按 metric_code 或 id 查询单个指标定义"""
    key = params.get("metric_code") or params.get("metric_id") or ""
    if not key:
        return ToolResult(ok=False, error="metric_code 或 metric_id 必填", data=None)
    try:
        row = _fetch_one(
            "SELECT * FROM metric_definition WHERE metric_code = ? OR id = ?",
            (key, key),
        )
        return ToolResult(ok=True, data=row)
    except Exception as e:
        logger.debug(f"query_existing_metric 失败: {e}")
        return ToolResult(ok=False, error=str(e), data=None)


def _validate_dsl_syntax(expr: str) -> tuple[bool, str]:
    """轻量安全校验：ast 解析 + 禁止 __ 访问 + 函数白名单"""
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        return False, f"语法错误: {e}"
    allowed_calls = {"rolling", "max", "min", "avg", "sum", "abs", "len"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            return False, f"禁止访问: {node.id}"
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            return False, f"禁止访问: {node.attr}"
        if isinstance(node, ast.Call):
            fname = ""
            if isinstance(node.func, ast.Name):
                fname = node.func.id
            elif isinstance(node.func, ast.Attribute):
                fname = node.func.attr
            if fname and fname not in allowed_calls:
                return False, f"不支持的函数调用: {fname}（仅允许 {sorted(allowed_calls)}）"
    return True, "语法有效"


async def _validate_metric_formula(params: dict) -> ToolResult:
    """校验指标公式 DSL 是否合法"""
    formula = params.get("formula") or ""
    if not formula:
        return ToolResult(ok=False, error="formula 必填")
    ok, msg = _validate_dsl_syntax(formula)
    return ToolResult(ok=ok, data={"formula": formula, "valid": ok, "message": msg}, error=None if ok else msg)


# ============================================================
# rule_advisor 工具
# ============================================================

async def _query_existing_rules(params: dict) -> ToolResult:
    """查询当前项目的规则（修正：project_version_id → 解析出 project_id 再查 rule_set）"""
    project_version_id = params.get("project_version_id") or ""
    try:
        project_id = project_version_id
        # rule_set 按 project_id 隔离；若传入的是 project_version_id，则解析其 project_id
        if project_version_id:
            pv = _fetch_one(
                "SELECT project_id FROM project_version WHERE id = ? OR version = ?",
                (project_version_id, project_version_id),
            )
            if pv and pv.get("project_id"):
                project_id = pv["project_id"]
        from services.rule_engine import load_rules_by_project

        rules = load_rules_by_project(project_id, active_only=False) if project_id else []
        data = [r if isinstance(r, dict) else getattr(r, "__dict__", r) for r in rules]
        return ToolResult(ok=True, data=data)
    except Exception as e:
        logger.debug(f"query_existing_rules 失败: {e}")
        return ToolResult(ok=False, error=str(e), data=[])


async def _query_rule_dsl_examples(params: dict) -> ToolResult:
    """返回规则 DSL 范例（供 LLM 参考）"""
    return ToolResult(ok=True, data=DSL_EXAMPLES)


async def _validate_rule_dsl(params: dict) -> ToolResult:
    """校验规则 DSL（condition 表达式）是否合法"""
    dsl = params.get("dsl") or params.get("condition") or ""
    if not dsl:
        return ToolResult(ok=False, error="dsl/condition 必填")
    ok, msg = _validate_dsl_syntax(dsl)
    return ToolResult(ok=ok, data={"dsl": dsl, "valid": ok, "message": msg}, error=None if ok else msg)


# ============================================================
# strategy_advisor 工具
# ============================================================

async def _query_existing_strategies(params: dict) -> ToolResult:
    """查询当前项目版本下的策略（strategy 按 project_version_id 隔离）"""
    project_version_id = params.get("project_version_id") or ""
    try:
        from services.strategy_engine import list_strategies

        rows = list_strategies(project_id=project_version_id) if project_version_id else []
        return ToolResult(ok=True, data=rows or [])
    except Exception as e:
        logger.debug(f"query_existing_strategies 失败: {e}")
        return ToolResult(ok=False, error=str(e), data=[])


async def _query_workflow_templates(params: dict) -> ToolResult:
    """查询审批流模板（按 project_id；NULL 表示只看全局默认）"""
    project_id = params.get("project_id") or params.get("project_version_id") or ""
    try:
        from services.workflow_template_service import list_templates

        rows = list_templates(project_id) if project_id else list_templates(None)
        return ToolResult(ok=True, data=rows or [])
    except Exception as e:
        logger.debug(f"query_workflow_templates 失败: {e}")
        return ToolResult(ok=False, error=str(e), data=[])


async def _validate_strategy_spec(params: dict) -> ToolResult:
    """校验策略 spec JSON（必填字段 + 动作类型白名单）"""
    spec = params.get("spec") or {}
    if isinstance(spec, str):
        try:
            spec = json.loads(spec)
        except json.JSONDecodeError as e:
            return ToolResult(ok=False, error=f"spec 不是合法 JSON: {e}")
    if not isinstance(spec, dict):
        return ToolResult(ok=False, error="spec 必须是对象")

    issues: list[str] = []
    if not spec.get("strategy_name"):
        issues.append("缺少 strategy_name")
    scope = spec.get("scope") or {}
    if scope and not isinstance(scope, dict):
        issues.append("scope 必须是对象")
    elif "color" in scope and not set(scope["color"]) <= {"RED", "YELLOW", "BLACK", "GREEN"}:
        issues.append("scope.color 含非法灯色")
    actions = spec.get("actions") or []
    allowed_actions = {"EMAIL", "SMS", "HOOK", "UPDATE_FIELD", "CREATE_TASK"}
    for i, a in enumerate(actions):
        at = (a.get("action_type") or a.get("type")) if isinstance(a, dict) else None
        if at not in allowed_actions:
            issues.append(f"actions[{i}] 动作类型非法: {at}")
        if at == "CREATE_TASK" and not a.get("due_hours"):
            issues.append(f"actions[{i}] CREATE_TASK 缺少 due_hours")
    ok = len(issues) == 0
    return ToolResult(
        ok=ok,
        data={"valid": ok, "issues": issues},
        error=None if ok else "；".join(issues),
    )


# ============================================================
# report_narrator 工具
# ============================================================

async def _query_diagnostic_run(params: dict) -> ToolResult:
    """查询诊断运行元数据"""
    run_id = params.get("run_id") or ""
    if not run_id:
        return ToolResult(ok=False, error="run_id 必填")
    try:
        row = _fetch_one("SELECT * FROM diagnostic_run WHERE id = ?", (run_id,))
        return ToolResult(ok=True, data=row)
    except Exception as e:
        logger.debug(f"query_diagnostic_run 失败: {e}")
        return ToolResult(ok=False, error=str(e), data=None)


async def _query_signals_by_run(params: dict) -> ToolResult:
    """查询某运行的全部信号（按指标值降序，限前 N 条）

    修正：diagnostic_signal 本身无 value 列，指标值在关联的 metric_snapshot.value；
    通过 LEFT JOIN 取出并排序，保留"按值降序"的原始意图。
    """
    run_id = params.get("run_id") or ""
    limit = int(params.get("limit") or 50)
    if not run_id:
        return ToolResult(ok=False, error="run_id 必填")
    try:
        rows = _fetch_all(
            "SELECT s.*, ms.value AS metric_value "
            "FROM diagnostic_signal s "
            "LEFT JOIN metric_snapshot ms ON ms.id = s.metric_snapshot_id "
            "WHERE s.run_id = ? ORDER BY ms.value DESC LIMIT ?",
            (run_id, limit),
        )
        return ToolResult(ok=True, data=rows)
    except Exception as e:
        logger.debug(f"query_signals_by_run 失败: {e}")
        return ToolResult(ok=False, error=str(e), data=[])


async def _query_metric_snapshots(params: dict) -> ToolResult:
    """查询指标快照（按 run / subject 过滤）"""
    run_id = params.get("run_id") or ""
    subject_id = params.get("subject_id") or ""
    limit = int(params.get("limit") or 50)
    try:
        if subject_id:
            rows = _fetch_all(
                "SELECT * FROM metric_snapshot WHERE subject_id = ? ORDER BY period DESC LIMIT ?",
                (subject_id, limit),
            )
        elif run_id:
            rows = _fetch_all(
                "SELECT * FROM metric_snapshot WHERE run_id = ? LIMIT ?",
                (run_id, limit),
            )
        else:
            return ToolResult(ok=False, error="run_id 或 subject_id 必填")
        return ToolResult(ok=True, data=rows)
    except Exception as e:
        logger.debug(f"query_metric_snapshots 失败: {e}")
        return ToolResult(ok=False, error=str(e), data=[])


async def _query_signals_summary(params: dict) -> ToolResult:
    """按灯色聚合某运行的信号数量"""
    run_id = params.get("run_id") or ""
    if not run_id:
        return ToolResult(ok=False, error="run_id 必填")
    try:
        rows = _fetch_all(
            "SELECT color, COUNT(*) AS cnt FROM diagnostic_signal WHERE run_id = ? GROUP BY color",
            (run_id,),
        )
        summary = {"BLACK": 0, "RED": 0, "YELLOW": 0, "GREEN": 0}
        for r in rows:
            c = r.get("color")
            if c in summary:
                summary[c] = r.get("cnt") or 0
        summary["TOTAL"] = sum(summary.values())
        return ToolResult(ok=True, data=summary)
    except Exception as e:
        logger.debug(f"query_signals_summary 失败: {e}")
        return ToolResult(ok=False, error=str(e), data={"BLACK": 0, "RED": 0, "YELLOW": 0, "GREEN": 0, "TOTAL": 0})


# ============================================================
# case_explainer 工具（修复 ghost 表/列问题）
# ============================================================

async def _query_case(params: dict) -> ToolResult:
    """查询诊断卡 + 关联 run 的 period/subject 信息"""
    case_id = params.get("case_id") or ""
    if not case_id:
        return ToolResult(ok=False, error="case_id 必填")
    try:
        row = _fetch_one(
            "SELECT c.*, r.period AS run_period, r.project_version_id "
            "FROM diagnostic_case c LEFT JOIN diagnostic_run r ON r.id = c.run_id "
            "WHERE c.id = ?",
            (case_id,),
        )
        if not row:
            return ToolResult(ok=False, error="诊断卡不存在", data=None)
        return ToolResult(ok=True, data=row)
    except Exception as e:
        logger.debug(f"query_case 失败: {e}")
        return ToolResult(ok=False, error=str(e), data=None)


async def _query_case_evidence(params: dict) -> ToolResult:
    """重建 case 证据包（真实来源：diagnostic_signal + rule_execution + rule_version）

    原 skills 直接查不存在的 case_evidence 表 → 永远返回空证据。
    """
    case_id = params.get("case_id") or ""
    if not case_id:
        return ToolResult(ok=False, error="case_id 必填")
    try:
        case = _fetch_one("SELECT * FROM diagnostic_case WHERE id = ?", (case_id,))
        if not case:
            return ToolResult(ok=False, error="诊断卡不存在", data=None)
        run_id = case.get("run_id")
        signals = _fetch_all(
            "SELECT id, domain, level, color, severity, classification, response_level, "
            "metric_snapshot_id, rule_execution_id, evidence "
            "FROM diagnostic_signal WHERE run_id = ?",
            (run_id,),
        )
        rule_executions = _fetch_all(
            "SELECT re.id, re.rule_version_id, re.subject_id, re.outputs, re.evidence, "
            "rv.dsl, rv.ruleset_id "
            "FROM rule_execution re "
            "LEFT JOIN rule_version rv ON rv.id = re.rule_version_id "
            "WHERE re.run_id = ?",
            (run_id,),
        )
        return ToolResult(ok=True, data={
            "signals": signals,
            "rule_executions": rule_executions,
            "case_color": case.get("overall_color"),
            "subject_id": case.get("subject_id"),
        })
    except Exception as e:
        logger.debug(f"query_case_evidence 失败: {e}")
        return ToolResult(ok=False, error=str(e), data={"signals": [], "rule_executions": []})


async def _query_related_cases(params: dict) -> ToolResult:
    """查询同主体的历史 case（修正：diagnostic_case 无 period 列，按 run 关联 period）"""
    subject_id = params.get("subject_id") or ""
    limit = int(params.get("limit") or 5)
    if not subject_id:
        return ToolResult(ok=False, error="subject_id 必填")
    try:
        rows = _fetch_all(
            "SELECT c.id, c.overall_color, c.classification, c.subject_type, "
            "r.period AS period "
            "FROM diagnostic_case c "
            "LEFT JOIN diagnostic_run r ON r.id = c.run_id "
            "WHERE c.subject_id = ? ORDER BY c.created_at DESC LIMIT ?",
            (subject_id, limit),
        )
        return ToolResult(ok=True, data=rows)
    except Exception as e:
        logger.debug(f"query_related_cases 失败: {e}")
        return ToolResult(ok=False, error=str(e), data=[])


async def _query_subject_history(params: dict) -> ToolResult:
    """查询主体多期指标历史（修正：metric_snapshot 的字段是 value，不是 metric_value）"""
    subject_id = params.get("subject_id") or ""
    periods = int(params.get("periods") or 6)
    if not subject_id:
        return ToolResult(ok=False, error="subject_id 必填")
    try:
        rows = _fetch_all(
            "SELECT period, metric_id, value, lineage, formula_version "
            "FROM metric_snapshot WHERE subject_id = ? ORDER BY period DESC LIMIT ?",
            (subject_id, periods),
        )
        return ToolResult(ok=True, data=rows)
    except Exception as e:
        logger.debug(f"query_subject_history 失败: {e}")
        return ToolResult(ok=False, error=str(e), data=[])


async def _write_case_comment(params: dict) -> ToolResult:
    """写入 AI 解释到 case_comment 表（修正：原 impl 写入不存在的 case_comment 表）"""
    case_id = params.get("case_id") or ""
    content = params.get("content") or ""
    comment_type = params.get("comment_type") or "AI_EXPLANATION"
    author_type = params.get("author_type") or "system-ai"
    trace_id = params.get("trace_id") or ""
    if not case_id:
        return ToolResult(ok=False, error="case_id 必填")
    from datetime import datetime
    from uuid import uuid4

    comment_id = f"comment_ai_{uuid4().hex[:12]}"
    try:
        from models.database import db_conn

        with db_conn() as conn:
            conn.execute(
                """INSERT INTO case_comment
                   (id, case_id, content, comment_type, author_type, trace_id, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    comment_id, case_id, content, comment_type, author_type,
                    trace_id, datetime.utcnow().isoformat(),
                ),
            )
        return ToolResult(ok=True, data={"comment_id": comment_id})
    except Exception as e:
        logger.warning(f"write_case_comment 失败（不阻塞主流程）: {e}")
        # 即使落库失败也返回一个 id，保证 Skill 流程不被打断
        return ToolResult(ok=False, error=str(e), data={"comment_id": comment_id})


# ============================================================
# 注册：把工具名与 Agent.tool_names 一一对应
# ============================================================

def _register_all() -> None:
    specs: list[ToolSpec] = [
        # 通用
        ToolSpec("query_project_versions", "查询诊断项目及其版本列表", _query_project_versions,
                 {"project_id": "可选，项目 ID 或 code"}, None),
        ToolSpec("query_subject_taxonomy", "返回 12 域分类/主体层级/大区枚举", _query_subject_taxonomy, {}, None),
        ToolSpec("query_domain_taxonomy", "返回 12 域分类", _query_domain_taxonomy, {}, "metric_advisor"),
        # metric_advisor
        ToolSpec("query_metric_list", "查询当前项目版本的指标定义列表", _query_metric_list,
                 {"project_version_id": "项目版本 ID"}, "metric_advisor"),
        ToolSpec("query_existing_metric", "按 code/id 查询单个指标定义", _query_existing_metric,
                 {"metric_code": "指标业务码", "metric_id": "指标 ID"}, "metric_advisor"),
        ToolSpec("validate_metric_formula", "校验指标公式 DSL 语法", _validate_metric_formula,
                 {"formula": "DSL 公式字符串"}, "metric_advisor"),
        # rule_advisor
        ToolSpec("query_existing_rules", "查询当前项目已配置规则", _query_existing_rules,
                 {"project_version_id": "项目版本 ID"}, "rule_advisor"),
        ToolSpec("query_rule_dsl_examples", "返回规则 DSL 范例", _query_rule_dsl_examples, {}, "rule_advisor"),
        ToolSpec("validate_rule_dsl", "校验规则 DSL 语法", _validate_rule_dsl,
                 {"dsl": "DSL 字符串", "condition": "等同 dsl"}, "rule_advisor"),
        # strategy_advisor
        ToolSpec("query_existing_strategies", "查询当前项目版本下的策略", _query_existing_strategies,
                 {"project_version_id": "项目版本 ID"}, "strategy_advisor"),
        ToolSpec("query_workflow_templates", "查询审批流模板", _query_workflow_templates,
                 {"project_id": "项目 ID（或 project_version_id）"}, "strategy_advisor"),
        ToolSpec("validate_strategy_spec", "校验策略 spec JSON", _validate_strategy_spec,
                 {"spec": "策略 spec 对象/JSON"}, "strategy_advisor"),
        # report_narrator
        ToolSpec("query_diagnostic_run", "查询诊断运行元数据", _query_diagnostic_run,
                 {"run_id": "诊断运行 ID"}, "report_narrator"),
        ToolSpec("query_signals_by_run", "查询运行下的信号列表", _query_signals_by_run,
                 {"run_id": "诊断运行 ID", "limit": "返回条数上限"}, "report_narrator"),
        ToolSpec("query_metric_snapshots", "查询指标快照", _query_metric_snapshots,
                 {"run_id": "诊断运行 ID", "subject_id": "主体 ID", "limit": "上限"}, "report_narrator"),
        ToolSpec("query_signals_summary", "按灯色聚合信号数量", _query_signals_summary,
                 {"run_id": "诊断运行 ID"}, "report_narrator"),
        # case_explainer
        ToolSpec("query_case", "查询诊断卡 + 关联 run 信息", _query_case,
                 {"case_id": "诊断卡 ID"}, "case_explainer"),
        ToolSpec("query_case_evidence", "重建 case 证据包（信号+规则执行+DSL）", _query_case_evidence,
                 {"case_id": "诊断卡 ID"}, "case_explainer"),
        ToolSpec("query_related_cases", "查询同主体历史 case", _query_related_cases,
                 {"subject_id": "主体 ID", "limit": "上限"}, "case_explainer"),
        ToolSpec("query_subject_history", "查询主体多期指标历史", _query_subject_history,
                 {"subject_id": "主体 ID", "periods": "期数"}, "case_explainer"),
        ToolSpec("write_case_comment", "写入 AI 解释到 case_comment 表", _write_case_comment,
                 {"case_id": "诊断卡 ID", "content": "解释文本", "trace_id": "追踪 ID"}, "case_explainer"),
    ]
    for s in specs:
        try:
            registry.register(s)
        except ValueError:
            pass  # 重复注册忽略


# 模块导入即注册（确保 import tools.impl 后 registry 已就绪）
_register_all()


__all__ = ["registry", "_register_all"]
