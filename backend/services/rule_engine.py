"""规则引擎 - YAML DSL + simpleeval 执行器

架构师方案 7.1 四层规则：
- L1 框架规则：通用灯色 / PDCA / 质量门禁 / 升级原则
- L2 域规则：S1 / Y/X / ABCD / 活动合规
- L3 项目规则：测试素 / 招待费 v4.20
- L4 运行知识：候选规则，不直接生效

B1 阶段（2026-07-25 招待费聚焦）：
- 规则定义全部从数据库加载（rule_version.dsl 字段存 YAML 字符串）
- 治理中心 UI 可直接 CRUD 规则版本
- 删除 load_rule_from_yaml / load_rules_from_dir（不再从 YAML 文件加载）

DSL 示例（YAML）：
    ruleId: D2.ENT.REP.V4_20
    version: 4.20.0
    scope: { subjectType: PERSON, domain: D2 }
    qualityGate: { completenessGte: 0.60 }
    inputs: [perfGroup, feeGroup, perfRankPercentile]
    decision:
      - when: "perfGroup == 'RED' and feeGroup == 'RED'"
        output: { classification: RISK, responseLevel: P0 }
      - otherwise: { classification: NONE }
    evidenceTemplate: "业绩组=${perfGroup}, 费用组=${feeGroup}"

执行原则：
- 同快照 + 同规则版本 = 同结果（可复算）
- 多规则并行时取灯色更严者（取严组合）
- 约束域 L1 优先级最高
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

import yaml
from loguru import logger
from simpleeval import simple_eval

from models.database import db_conn


# ============================================================
# 数据结构
# ============================================================

# 灯色严重度排序（绿<黄<红<黑）
COLOR_SEVERITY = {"GREEN": 0, "YELLOW": 1, "RED": 2, "BLACK": 3}


@dataclass
class RuleContext:
    """规则执行上下文"""
    subject_id: str
    period: str
    inputs: dict[str, Any] = field(default_factory=dict)
    run_id: Optional[str] = None
    org_snapshot_id: Optional[str] = None
    completeness: float = 1.0


@dataclass
class RuleResult:
    """单规则执行结果"""
    rule_id: str
    rule_version: str
    clause: Optional[str] = None
    matched: bool = False
    output: dict[str, Any] = field(default_factory=dict)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    inputs_hash: Optional[str] = None

    @property
    def color(self) -> Optional[str]:
        return self.output.get("color")

    @property
    def classification(self) -> Optional[str]:
        return self.output.get("classification")

    @property
    def response_level(self) -> Optional[str]:
        return self.output.get("responseLevel")


@dataclass
class RuleDefinition:
    """规则定义（解析自 YAML DSL）"""
    rule_id: str
    version: str
    scope: dict[str, Any]
    quality_gate: dict[str, Any] = field(default_factory=dict)
    inputs: list[str] = field(default_factory=list)
    decision: list[dict[str, Any]] = field(default_factory=list)
    evidence_template: Optional[str] = None
    effective_from: Optional[str] = None
    effective_to: Optional[str] = None
    layer: str = "L3"
    raw_dsl: Optional[str] = None
    rule_version_id: Optional[str] = None  # 数据库主键
    project_id: Optional[str] = None  # P0-2 多项目支撑：规则所属项目（NULL=全局共享）


# ============================================================
# 规则加载（仅从 DB，DSL 是 rule_version.dsl 字段的 YAML 字符串）
# ============================================================

def _parse_dsl(dsl_str: str) -> RuleDefinition:
    """从 YAML 字符串解析规则定义（内部辅助函数）

    支持两种格式：
    1. 单文档 YAML（一条规则）：ruleId 在顶层
    2. 多文档 YAML（多条规则用 --- 分隔）：返回第一条带 ruleId 的规则

    当一个 rule_version 包含多条规则（如 D2.ENT.REP.V4_20 含主规则 + 子规则），
    DSL 字段会存为多文档 YAML；这里只返回第一条作为"主规则"，其余规则由
    调用方通过其他 rule_version_id 单独加载。
    """
    docs = list(yaml.safe_load_all(dsl_str))
    for doc in docs:
        if doc and "ruleId" in doc:
            return RuleDefinition(
                rule_id=doc["ruleId"],
                version=str(doc["version"]),
                scope=doc.get("scope", {}),
                quality_gate=doc.get("qualityGate", {}),
                inputs=doc.get("inputs", []),
                decision=doc.get("decision", []),
                evidence_template=doc.get("evidenceTemplate"),
                effective_from=doc.get("effectivePeriod", {}).get("from") if isinstance(doc.get("effectivePeriod"), dict) else None,
                effective_to=doc.get("effectivePeriod", {}).get("to") if isinstance(doc.get("effectivePeriod"), dict) else None,
                layer=doc.get("layer", "L3"),
                raw_dsl=dsl_str,
            )
    raise ValueError("DSL 中未找到任何带 ruleId 字段的文档")


def load_rule_from_db(rule_version_id: str) -> Optional[RuleDefinition]:
    """从数据库加载规则版本（按 rule_version.id 主键）

    Args:
        rule_version_id: rule_version 表主键
    """
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT id, dsl, version FROM rule_version WHERE id = ?",
            (rule_version_id,)
        )
        row = cur.fetchone()
        if not row:
            return None
        try:
            rule = _parse_dsl(row["dsl"])
            rule.rule_version_id = row["id"]
            return rule
        except Exception as e:
            logger.error(f"解析规则 DSL 失败 {rule_version_id}: {e}")
            return None


def load_rules_by_project(
    project_id: str,
    *,
    active_only: bool = True,
) -> list[RuleDefinition]:
    """按项目加载所有规则版本

    适用场景：诊断运行时按项目拉取完整规则集

    P0-2 多项目支撑（2026-07-25）：
    - 项目隔离：project_id 相等的规则 + project_id IS NULL（全局共享）
    - 同 rule_id 重复时优先取项目级（project_id = ?）

    Args:
        project_id: 项目 ID
        active_only: 是否仅取 approval_status='ACTIVE' 的版本
    """
    sql = (
        "SELECT rv.id, rv.dsl, rv.version, rv.approval_status, rs.layer, rv.project_id "
        "FROM rule_version rv "
        "LEFT JOIN rule_set rs ON rs.id = rv.ruleset_id "
        "WHERE (rv.project_id = ? OR rv.project_id IS NULL)"
    )
    params: tuple = (project_id,)
    if active_only:
        # 兼容 APPROVED/ACTIVE 两种状态
        sql += " AND rv.approval_status IN ('ACTIVE', 'APPROVED')"

    sql += " ORDER BY CASE WHEN rv.project_id = ? THEN 0 ELSE 1 END, rs.layer, rv.id"
    params += (project_id,)

    rules: list[RuleDefinition] = []
    seen_rule_ids: set[str] = set()
    with db_conn() as conn:
        cur = conn.execute(sql, params)
        for row in cur.fetchall():
            rule = _parse_dsl(row["dsl"])
            rule.rule_version_id = row["id"]
            rule.project_id = row["project_id"]
            if rule.rule_id not in seen_rule_ids:
                seen_rule_ids.add(rule.rule_id)
                rules.append(rule)
    # 按 layer + rule_id 重排（项目级优先于全局）
    rules.sort(key=lambda r: (
        r.layer or "ZZ",
        r.rule_id,
        0 if r.project_id == project_id else 1,
    ))
    return rules


def load_global_rules(*, active_only: bool = True) -> list[RuleDefinition]:
    """加载所有 project_id IS NULL 的全局规则"""
    sql = (
        "SELECT rv.id, rv.dsl, rv.version, rv.approval_status, rs.layer, rv.project_id "
        "FROM rule_version rv "
        "LEFT JOIN rule_set rs ON rs.id = rv.ruleset_id "
        "WHERE rv.project_id IS NULL"
    )
    if active_only:
        sql += " AND rv.approval_status IN ('ACTIVE', 'APPROVED')"
    sql += " ORDER BY rs.layer, rv.id"

    rules: list[RuleDefinition] = []
    with db_conn() as conn:
        cur = conn.execute(sql)
        for row in cur.fetchall():
            try:
                rule = _parse_dsl(row["dsl"])
                rule.rule_version_id = row["id"]
                rule.project_id = None
                rules.append(rule)
            except Exception as e:
                logger.error(f"解析全局规则 DSL 失败 {row.get('id')}: {e}")
    return rules


def save_rule_to_db(
    rule_version_id: str,
    *,
    project_id: str,
    rule_id: str,
    version: str,
    dsl: str,
    status: str = "DRAFT",
    layer: str = "L3",
    description: Optional[str] = None,
    created_by: Optional[str] = None,
) -> str:
    """保存/更新规则版本到数据库

    用于治理中心 UI 提交规则变更。

    设计：
    - ruleset_id 由 (project_id, layer, rule_id 派生 code) 唯一确定：
      * 先查是否已存在同 code 的 rule_set
      * 不存在则创建（code=L_<layer>_<rule_id>_<project_id 或 GLOBAL>）
    - approval_status 映射：status -> approval_status
    - change_note 存 description（保留 change_note 语义）
    """
    import uuid

    rid = rule_version_id or f"rv_{uuid.uuid4().hex[:12]}"
    now = datetime.now().isoformat()

    # 派生 ruleset code
    rs_code = f"L_{layer}_{rule_id}_{project_id or 'GLOBAL'}"
    rs_id = f"rs_{uuid.uuid5(uuid.NAMESPACE_OID, rs_code).hex[:16]}"

    with db_conn() as conn:
        # 1. 找或创建 rule_set
        cur = conn.execute(
            "SELECT id FROM rule_set WHERE code = ? LIMIT 1", (rs_code,)
        )
        row = cur.fetchone()
        if row:
            rs_id = row["id"]
        else:
            conn.execute(
                """
                INSERT INTO rule_set
                    (id, code, name, domain, layer, description, project_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rs_id, rs_code, f"{layer} 规则集 {rule_id}", "D2.ENT",
                    layer, description or "", project_id, now, now,
                ),
            )

        # 2. upsert rule_version
        # 用 approval_status 列；status 字段做兼容映射
        approval_status = "ACTIVE" if status.upper() in ("ACTIVE", "APPROVED") else "DRAFT"
        try:
            conn.execute(
                """
                INSERT INTO rule_version
                    (id, ruleset_id, version, dsl, approval_status,
                     change_note, project_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON DUPLICATE KEY UPDATE
                    dsl = VALUES(dsl),
                    approval_status = VALUES(approval_status),
                    change_note = VALUES(change_note),
                    project_id = VALUES(project_id),
                    updated_at = VALUES(updated_at)
                """,
                (
                    rid, rs_id, version, dsl, approval_status,
                    description or "", project_id, now, now,
                ),
            )
        except Exception as e:
            logger.error(f"保存规则版本失败 rid={rid} rs={rs_id} v={version}: {e}")
            raise
        conn.commit()
        # 注：MySQL 8 在 (ruleset_id, version) 联合唯一约束冲突时，
        # ON DUPLICATE KEY UPDATE 会更新已有行的所有字段（id 除外），
        # 新 id 不会写入。创建新规则时若 (rs_id, version) 已存在，
        # 返回已存在的 id（让调用方能定位到该规则）。
        if not rule_version_id:
            with db_conn() as _chk_conn:
                _cur = _chk_conn.execute(
                    "SELECT id FROM rule_version WHERE ruleset_id = ? AND version = ?",
                    (rs_id, version),
                )
                _row = _cur.fetchone()
                if _row and _row["id"] != rid:
                    rid = _row["id"]
    logger.info(
        f"保存规则版本: {rid} (rule={rule_id}, project={project_id}, layer={layer}, "
        f"ruleset={rs_id}, status={approval_status}, actor={created_by})"
    )
    return rid


# ============================================================
# 规则执行
# ============================================================

def _hash_inputs(inputs: dict[str, Any]) -> str:
    """计算输入哈希（用于可复算性验证）"""
    canonical = json.dumps(inputs, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _safe_eval(expr: str, names: dict[str, Any]) -> bool:
    """安全求值表达式（simpleeval）"""
    try:
        result = simple_eval(expr, names=names)
        return bool(result)
    except Exception as e:
        logger.debug(f"表达式求值失败 '{expr}': {e}")
        return False


def _render_evidence(template: str, names: dict[str, Any]) -> str:
    """渲染证据模板（简单字符串插值，非 Jinja2）"""
    try:
        return template.format(**names)
    except Exception:
        try:
            # 支持 ${var} 风格
            result = template
            for k, v in names.items():
                result = result.replace(f"${{{k}}}", str(v))
            return result
        except Exception:
            return template


def evaluate_rule(rule: RuleDefinition, ctx: RuleContext) -> RuleResult:
    """执行单条规则

    流程：
    1. 质量门禁检查（completeness < gate → 跳过判定，标 BLACK）
    2. 输入完整性检查
    3. 决策表求值（按顺序匹配 when，命中即返回）
    4. 否则走 otherwise
    5. 生成证据
    """
    names = dict(ctx.inputs)
    required = set(rule.inputs) - {"completeness"}
    completeness = ctx.completeness
    if required:
        present = sum(names.get(key) is not None for key in required)
        completeness = min(completeness, present / len(required))
    names["completeness"] = completeness
    inputs_hash = _hash_inputs(names)

    # 质量门禁
    gate_threshold = rule.quality_gate.get("completenessGte", 0.0)
    if completeness < gate_threshold:
        return RuleResult(
            rule_id=rule.rule_id,
            rule_version=rule.version,
            clause="QUALITY_GATE_FAILED",
            matched=True,
            output={
                "color": "BLACK",
                "classification": "DATA_BLOCKED",
                "responseLevel": "P0",
                "reason": f"数据完整度 {completeness:.2f} < 门禁 {gate_threshold}",
            },
            evidence=[{
                "metric_id": None,
                "description": f"数据完整度 {completeness:.2f} 低于门禁 {gate_threshold}",
                "clause": "QUALITY_GATE",
            }],
            inputs_hash=inputs_hash,
        )

    # 决策表求值
    for idx, branch in enumerate(rule.decision):
        when_expr = branch.get("when")
        if when_expr is None:
            # otherwise 分支
            continue
        if _safe_eval(when_expr, names):
            output = branch.get("output", {})
            evidence = [{
                "rule_id": rule.rule_id,
                "rule_version": rule.version,
                "clause": f"R{idx+1}",
                "matched_expr": when_expr,
                "inputs": dict(names),
            }]
            if rule.evidence_template:
                evidence.append({
                    "description": _render_evidence(rule.evidence_template, names)
                })
            return RuleResult(
                rule_id=rule.rule_id,
                rule_version=rule.version,
                clause=f"R{idx+1}",
                matched=True,
                output=output,
                evidence=evidence,
                inputs_hash=inputs_hash,
            )

    # otherwise
    for branch in rule.decision:
        if "when" not in branch or branch.get("when") is None:
            output = branch.get("output", branch.get("otherwise", {}))
            return RuleResult(
                rule_id=rule.rule_id,
                rule_version=rule.version,
                clause="OTHERWISE",
                matched=True,
                output=output if isinstance(output, dict) else {},
                evidence=[{
                    "rule_id": rule.rule_id,
                    "rule_version": rule.version,
                    "clause": "OTHERWISE",
                    "inputs": dict(names),
                }],
                inputs_hash=inputs_hash,
            )

    # 无任何分支匹配
    return RuleResult(
        rule_id=rule.rule_id,
        rule_version=rule.version,
        matched=False,
        output={},
        inputs_hash=inputs_hash,
    )


# ============================================================
# 多规则组合
# ============================================================

def combine_results_severity(results: list[RuleResult]) -> RuleResult:
    """取严组合：取灯色最严的结果（架构师 7.2 取严原则）"""
    if not results:
        return RuleResult(rule_id="COMBINED", rule_version="0", matched=False)

    # 按 color severity 排序，取最严
    def severity(r: RuleResult) -> int:
        return COLOR_SEVERITY.get(r.color or "GREEN", 0)

    sorted_results = sorted(results, key=severity, reverse=True)
    strictest = sorted_results[0]

    # 合并证据
    all_evidence = []
    for r in results:
        all_evidence.extend(r.evidence)

    return RuleResult(
        rule_id="COMBINED",
        rule_version="1.0.0",
        clause=strictest.clause,
        matched=True,
        output=strictest.output,
        evidence=all_evidence,
        inputs_hash=strictest.inputs_hash,
    )


def evaluate_rule_set(rules: list[RuleDefinition], ctx: RuleContext) -> RuleResult:
    """执行规则集，取严组合"""
    results = [evaluate_rule(r, ctx) for r in rules if _is_rule_applicable(r, ctx)]
    matched = [r for r in results if r.matched]
    if not matched:
        return RuleResult(rule_id="RULESET", rule_version="0", matched=False)
    return combine_results_severity(matched)


def _is_rule_applicable(rule: RuleDefinition, ctx: RuleContext) -> bool:
    """检查规则是否适用于当前上下文（按 scope）"""
    scope = rule.scope
    if not scope:
        return True
    # 检查 domain 匹配（输入中应有 domain 字段）
    rule_domain = scope.get("domain")
    if rule_domain not in (None, "ANY") and ctx.inputs.get("domain") and rule_domain != ctx.inputs["domain"]:
        return False
    # 检查 subjectType
    rule_subject_type = scope.get("subjectType")
    if rule_subject_type not in (None, "ANY") and ctx.inputs.get("subjectType") and rule_subject_type != ctx.inputs["subjectType"]:
        return False
    # 月度或季度与规则生效月份有交集时可用。
    start, end = _period_months(ctx.period)
    if rule.effective_from and end < str(rule.effective_from)[:7]:
        return False
    if rule.effective_to and start > str(rule.effective_to)[:7]:
        return False
    return True


def _period_months(period: str) -> tuple[str, str]:
    if len(period) == 7 and period[5] == "Q" and period[6] in "1234":
        month = (int(period[6]) - 1) * 3 + 1
        return f"{period[:4]}-{month:02}", f"{period[:4]}-{month + 2:02}"
    return period[:7], period[:7]


# ============================================================
# 执行记录持久化
# ============================================================

def persist_execution(result: RuleResult, ctx: RuleContext, rule: RuleDefinition, conn) -> str:
    import uuid

    execution_id = f"re_{uuid.uuid4().hex}"
    frozen_context = {
        "subject_id": ctx.subject_id, "period": ctx.period, "inputs": ctx.inputs,
        "run_id": ctx.run_id, "org_snapshot_id": ctx.org_snapshot_id, "completeness": ctx.completeness,
    }
    conn.execute("""
        INSERT INTO rule_execution
        (id, run_id, rule_version_id, subject_id, inputs_hash, outputs, evidence, executed_at,
         frozen_context, frozen_dsl)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        execution_id, ctx.run_id, rule.rule_version_id, ctx.subject_id, result.inputs_hash,
        json.dumps(result.output, ensure_ascii=False, default=str),
        json.dumps(result.evidence, ensure_ascii=False, default=str),
        datetime.now().isoformat(), json.dumps(frozen_context, ensure_ascii=False, default=str), rule.raw_dsl,
    ))
    return execution_id


# ============================================================
# 影子运行 / 回放
# ============================================================

def simulate_rule(rule: RuleDefinition, subjects: list[RuleContext]) -> list[RuleResult]:
    """影子运行：对新规则在历史对象上模拟执行，返回结果对比"""
    return [evaluate_rule(rule, ctx) for ctx in subjects]


def replay_run(run_id: str) -> list[RuleResult]:
    """以冻结规则和输入复算，旧记录返回已保存的输出。"""
    with db_conn() as conn:
        rows = conn.execute(
            """SELECT re.*, rv.version FROM rule_execution re LEFT JOIN rule_version rv
               ON rv.id = re.rule_version_id WHERE re.run_id = ? ORDER BY re.executed_at, re.id""",
            (run_id,),
        ).fetchall()
    return [_replay_execution(row) for row in rows]


def _replay_execution(row) -> RuleResult:
    if row["frozen_context"] and row["frozen_dsl"]:
        return evaluate_rule(_parse_dsl(row["frozen_dsl"]), RuleContext(**json.loads(row["frozen_context"])))
    return RuleResult(
        rule_id=row["rule_version_id"], rule_version=row["version"] or "", matched=True,
        output=json.loads(row["outputs"] or "{}"), evidence=json.loads(row["evidence"] or "[]"),
        inputs_hash=row["inputs_hash"],
    )


def verify_run_replay(run_id: str) -> Optional[dict[str, Any]]:
    with db_conn() as conn:
        run = conn.execute("SELECT status, org_snapshot_id FROM diagnostic_run WHERE id = ?", (run_id,)).fetchone()
        if not run:
            return None
        executions = conn.execute("SELECT * FROM rule_execution WHERE run_id = ?", (run_id,)).fetchall()
        signals = conn.execute(
            "SELECT subject_id, domain, color FROM diagnostic_signal WHERE run_id = ?", (run_id,),
        ).fetchall()
        cards = conn.execute(
            "SELECT subject_id, overall_color FROM diagnostic_case WHERE run_id = ?", (run_id,),
        ).fetchall()

    if run["status"] != "COMPLETED" or not run["org_snapshot_id"] or any(
        not row["frozen_context"] or not row["frozen_dsl"] for row in executions
    ):
        return {"run_id": run_id, "status": "UNAVAILABLE"}

    domain_colors = {}
    rule_differences = 0
    for row in executions:
        context = json.loads(row["frozen_context"])
        result = _replay_execution(row)
        if (
            result.output != json.loads(row["outputs"])
            or result.evidence != json.loads(row["evidence"])
            or result.inputs_hash != row["inputs_hash"]
        ):
            rule_differences += 1
        if result.matched:
            key = (row["subject_id"], context["inputs"]["domain"])
            color = result.color or "GREEN"
            domain_colors[key] = _strictest_replayed_color(domain_colors.get(key, "GREEN"), color)

    signal_differences = 0
    subject_colors = {}
    for signal in signals:
        subject = signal["subject_id"]
        color = domain_colors.get((subject, signal["domain"]), "GREEN")
        signal_differences += color != signal["color"]
        subject_colors[subject] = _strictest_replayed_color(subject_colors.get(subject, "GREEN"), color)
    case_differences = sum(subject_colors.get(card["subject_id"]) != card["overall_color"] for card in cards)
    return {
        "run_id": run_id,
        "status": "DIFFERENT" if rule_differences or signal_differences or case_differences else "MATCH",
        "rule_differences": rule_differences,
        "signal_differences": signal_differences,
        "case_differences": case_differences,
    }


def _strictest_replayed_color(first: str, second: str) -> str:
    return max((first, second), key=lambda color: COLOR_SEVERITY.get(color, 0))
