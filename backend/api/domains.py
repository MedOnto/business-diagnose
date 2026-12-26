"""12 域元数据 API · v7.1 G-3 + v7.2 规则引擎联动 + v7.3 治理仪表盘

提供：
- GET  /api/v1/domains/domains              12 域元数据 + 落地状态
- POST /api/v1/domains/domains/check-combo  域组合联动分析（v7.2）
- GET  /api/v1/domains/domains/dashboard    12 域治理仪表盘（v7.3 · 落地度/活跃项目/灯色分布）

域的"就绪度"通过扫描 backend/rules/L2/ 目录下 d*_*.yaml 文件自动识别。
业务来源：架构师方案 §5.2 / §12 / §13.1
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException

from models.database import db_conn

router = APIRouter()


# ============================================================
# 12 域元数据（架构师 §5.2 / §12）
# 顺序：结果圈 → 直接驱动 → 间接驱动 → 约束圈
# ============================================================
DOMAINS: list[dict] = [
    # 结果圈
    {"code": "D1", "name_zh": "收入健康度", "name_en": "Revenue Health", "ring": "outcome", "ring_zh": "结果圈", "ring_en": "Outcome"},
    {"code": "D2", "name_zh": "费用健康度", "name_en": "Expense Health", "ring": "outcome", "ring_zh": "结果圈", "ring_en": "Outcome", "subitems": ["D2-ENT"]},
    # 直接驱动
    {"code": "D4", "name_zh": "业务行为", "name_en": "Business Behavior", "ring": "direct", "ring_zh": "直接驱动", "ring_en": "Direct Driver"},
    {"code": "D5", "name_zh": "客户开发", "name_en": "Customer Acquisition", "ring": "direct", "ring_zh": "直接驱动", "ring_en": "Direct Driver"},
    {"code": "D6", "name_zh": "客户管理", "name_en": "Customer Management", "ring": "direct", "ring_zh": "直接驱动", "ring_en": "Direct Driver"},
    {"code": "D7", "name_zh": "准入管理", "name_en": "Access Management", "ring": "direct", "ring_zh": "直接驱动", "ring_en": "Direct Driver"},
    # 间接驱动
    {"code": "D3", "name_zh": "资源效能", "name_en": "Resource Efficiency", "ring": "indirect", "ring_zh": "间接驱动", "ring_en": "Indirect Driver"},
    {"code": "D8", "name_zh": "市场环境", "name_en": "Market Environment", "ring": "indirect", "ring_zh": "间接驱动", "ring_en": "Indirect Driver"},
    {"code": "D9", "name_zh": "能力建设", "name_en": "Capability Building", "ring": "indirect", "ring_zh": "间接驱动", "ring_en": "Indirect Driver"},
    {"code": "D10", "name_zh": "管理协同", "name_en": "Management Collaboration", "ring": "indirect", "ring_zh": "间接驱动", "ring_en": "Indirect Driver"},
    # 约束圈
    {"code": "D11", "name_zh": "合规边界", "name_en": "Compliance Boundary", "ring": "constraint", "ring_zh": "约束圈", "ring_en": "Constraint"},
    {"code": "D12", "name_zh": "战略对齐", "name_en": "Strategic Alignment", "ring": "constraint", "ring_zh": "约束圈", "ring_en": "Constraint"},
]


# ============================================================
# v7.2 联动：已落地域 → L2 规则集 code 映射
# ============================================================
DOMAIN_RULE_MAP: dict[str, dict] = {
    "D1": {"rule_code": "L2_D1_REVENUE", "rule_name_zh": "收入域规则", "data_check": "诊断运行 + 指标快照表（metric_snapshot）", "fallback": None},
    "D2": {"rule_code": "L2_D2_EXPENSE", "rule_name_zh": "费用域规则", "data_check": "诊断运行 + 费用相关 metric_snapshot", "fallback": None},
    "D4": {"rule_code": "L2_D4_ACTIVITY", "rule_name_zh": "活动域规则", "data_check": "诊断运行 + 活动相关 metric_snapshot", "fallback": None},
    "D5": {"rule_code": "L2_D5_DEVELOPMENT", "rule_name_zh": "开发域规则", "data_check": "诊断运行 + 开发相关 metric_snapshot", "fallback": None},
}

# 预留域 → L4 fallback + 治理角色
DOMAIN_RESERVED_FALLBACK: dict[str, dict] = {
    "D3":  {"fallback_zh": "L4 知识兜底 + 治理审批", "governance_role": "ADMIN"},
    "D6":  {"fallback_zh": "L4 知识兜底 + 治理审批", "governance_role": "ADMIN"},
    "D7":  {"fallback_zh": "L4 知识兜底 + 治理审批", "governance_role": "ADMIN"},
    "D8":  {"fallback_zh": "L4 知识兜底 + 治理审批", "governance_role": "ADMIN"},
    "D9":  {"fallback_zh": "L4 知识兜底 + 治理审批", "governance_role": "ADMIN"},
    "D10": {"fallback_zh": "L4 知识兜底 + 治理审批", "governance_role": "ADMIN"},
    "D11": {"fallback_zh": "硬规则（合规优先）+ 治理审批", "governance_role": "COMPLIANCE"},
    "D12": {"fallback_zh": "L4 知识兜底 + 战略主题关联", "governance_role": "ADMIN"},
}


def _detect_ready_domains() -> set[str]:
    """扫描 backend/rules/L2/ 下的 d*_*.yaml 文件，提取 d 后的数字作为已就绪域。"""
    rules_dir = Path(__file__).resolve().parents[1] / "rules" / "L2"
    ready: set[str] = set()
    if not rules_dir.exists():
        return ready
    for f in rules_dir.glob("d*_*.yaml"):
        name = f.stem
        if name.startswith("d") and len(name) > 1 and name[1].isdigit():
            num = ""
            for ch in name[1:]:
                if ch.isdigit():
                    num += ch
                else:
                    break
            if num:
                ready.add(f"D{num}")
    return ready


@router.get("/domains", summary="查询 12 域元数据 + 落地状态")
def list_domains() -> dict:
    """返回 12 域元数据（架构师 §5.2 / §12），含落地状态由 L2 YAML 自动探测。"""
    ready = _detect_ready_domains()
    domains = []
    for d in DOMAINS:
        item = {**d, "status": "READY" if d["code"] in ready else "RESERVED"}
        if "subitems" not in item:
            item["subitems"] = []
        domains.append(item)
    return {
        "domains": domains,
        "rings": [
            {"key": "outcome", "label_zh": "结果圈", "label_en": "Outcome", "order": 1},
            {"key": "direct", "label_zh": "直接驱动", "label_en": "Direct Driver", "order": 2},
            {"key": "indirect", "label_zh": "间接驱动", "label_en": "Indirect Driver", "order": 3},
            {"key": "constraint", "label_zh": "约束圈", "label_en": "Constraint", "order": 4},
        ],
        "ready_count": len(ready),
        "total_count": len(DOMAINS),
    }


@router.post("/domains/check-combo", summary="域组合联动分析（v7.2）")
def check_domain_combo(req: dict) -> dict:
    """输入域 code 数组，返回：
    - ready: 已落地域列表（含自动绑定的 L2 规则集）
    - reserved: 预留域列表（含 L4 fallback + 治理角色）
    - missing_data: 数据源不全的已落地域
    - governance_required: 是否需要治理审批
    - snapshot: 可直接嵌入 ten_field_spec.domain_combo 的快照
    """
    codes: list[str] = req.get("codes", []) or req.get("domains", [])
    if not isinstance(codes, list):
        raise HTTPException(status_code=400, detail="codes 必须是数组")
    codes = [str(c).strip().upper() for c in codes if str(c).strip()]
    seen: set[str] = set()
    codes = [c for c in codes if not (c in seen or seen.add(c))]

    ready_items: list[dict] = []
    reserved_items: list[dict] = []
    missing_data: list[str] = []

    for c in codes:
        if c in DOMAIN_RULE_MAP:
            ready_items.append({
                "code": c,
                "rule_code": DOMAIN_RULE_MAP[c]["rule_code"],
                "rule_name_zh": DOMAIN_RULE_MAP[c]["rule_name_zh"],
                "data_check": DOMAIN_RULE_MAP[c]["data_check"],
            })
        elif c in DOMAIN_RESERVED_FALLBACK:
            reserved_items.append({
                "code": c,
                "fallback": DOMAIN_RESERVED_FALLBACK[c]["fallback_zh"],
                "governance_role": DOMAIN_RESERVED_FALLBACK[c]["governance_role"],
            })
        else:
            missing_data.append(c)

    return {
        "codes": codes,
        "ready": ready_items,
        "reserved": reserved_items,
        "missing_data": missing_data,
        "linked_rule_sets": [r["rule_code"] for r in ready_items],
        "governance_required": len(reserved_items) > 0,
        "summary": {
            "ready_count": len(ready_items),
            "reserved_count": len(reserved_items),
            "missing_count": len(missing_data),
        },
        "snapshot": {
            "codes": codes,
            "ready": [r["code"] for r in ready_items],
            "reserved": [r["code"] for r in reserved_items],
            "linked_rule_sets": [r["rule_code"] for r in ready_items],
            "needs_governance": len(reserved_items) > 0,
            "checked_at": datetime.now().isoformat(),
        },
    }


# ============================================================
# v7.3 治理仪表盘：12 域 × 落地度 / 活跃项目 / 灯色分布
# ============================================================

# 灯色定义（与 metric_service._evaluate_color 一致：GREEN/YELLOW/RED/BLACK）
LIGHT_COLORS = ["GREEN", "YELLOW", "RED", "BLACK"]


@router.get("/domains/dashboard", summary="12 域治理仪表盘（v7.3）")
def get_domains_dashboard() -> dict:
    """聚合每个域的：
    - status: READY / RESERVED（L2 规则 YAML 是否落地）
    - active_projects: 当前 ACTIVE/PUBLISHED 状态且 domain_scope 包含该域的项目数
    - light_distribution: 该域本月 diagnostic_signal 的灯色计数 {GREEN/YELLOW/RED/BLACK}
    - top_subjects: 该域信号数 TOP 3 主体（subject_id）
    - last_signal_at: 该域最近一次信号时间

    总览：ready_count / total_count / 活跃项目总数 / 灯色总分布 / 落地率
    """
    ready = _detect_ready_domains()
    period = datetime.now().strftime("%Y-%m")

    # 一次性查全部数据，避免 N+1
    with db_conn() as conn:
        # ① 项目 × 域范围（解析 comma/semicolon 拆分）
        proj_rows = conn.execute(
            "SELECT id, code, name, status, domain_scope FROM diagnostic_project"
        ).fetchall()
        proj_domain_count: dict[str, int] = {d["code"]: 0 for d in DOMAINS}
        proj_by_domain: dict[str, list[dict]] = {d["code"]: [] for d in DOMAINS}
        active_proj_total = 0
        for r in proj_rows:
            if r["status"] in ("ACTIVE", "PUBLISHED"):
                active_proj_total += 1
            scope = (r["domain_scope"] or "").replace(";", ",")
            for token in scope.split(","):
                code = token.strip().upper()
                if code in proj_domain_count:
                    proj_domain_count[code] += 1
                    proj_by_domain[code].append({
                        "id": r["id"],
                        "code": r["code"],
                        "name": r["name"],
                        "status": r["status"],
                    })

        # ② 本月信号 × 域 → 灯色分布 + TOP 主体
        sig_rows = conn.execute(
            """SELECT domain, color, subject_id, created_at
               FROM diagnostic_signal
               WHERE created_at LIKE ? OR created_at LIKE ?""",
            (f"{period}%", f"%-{period.split('-')[1]}%"),
        ).fetchall()

        sig_color_count: dict[str, Counter] = {d["code"]: Counter() for d in DOMAINS}
        sig_subject_count: dict[str, Counter] = {d["code"]: Counter() for d in DOMAINS}
        sig_last_at: dict[str, str | None] = {d["code"]: None for d in DOMAINS}
        total_color = Counter()

        for s in sig_rows:
            d_code = (s["domain"] or "").upper()
            color = (s["color"] or "GREEN").upper()
            if d_code not in sig_color_count:
                continue
            sig_color_count[d_code][color] += 1
            total_color[color] += 1
            if s["subject_id"]:
                sig_subject_count[d_code][s["subject_id"]] += 1
            ts = s["created_at"]
            if ts and (sig_last_at[d_code] is None or ts > sig_last_at[d_code]):
                sig_last_at[d_code] = ts

    # 拼装每个域卡片
    domain_cards: list[dict] = []
    for d in DOMAINS:
        code = d["code"]
        is_ready = code in ready
        # 灯色分布：补齐 0 项
        light_dist = {c: sig_color_count[code].get(c, 0) for c in LIGHT_COLORS}
        sig_total = sum(light_dist.values())
        # 治理分 = 红灯+黑灯占比（越高越需关注）
        if sig_total > 0:
            risk_ratio = round((light_dist["RED"] + light_dist["BLACK"]) / sig_total, 3)
        else:
            risk_ratio = 0.0
        top_subjects = [
            {"subject_id": sid, "count": cnt}
            for sid, cnt in sig_subject_count[code].most_common(3)
        ]
        domain_cards.append({
            "code": code,
            "name_zh": d["name_zh"],
            "name_en": d["name_en"],
            "ring": d["ring"],
            "ring_zh": d["ring_zh"],
            "ring_en": d["ring_en"],
            "subitems": d.get("subitems", []),
            "status": "READY" if is_ready else "RESERVED",
            "rule_code": DOMAIN_RULE_MAP.get(code, {}).get("rule_code"),
            "fallback": DOMAIN_RESERVED_FALLBACK.get(code, {}).get("fallback_zh"),
            "governance_role": DOMAIN_RESERVED_FALLBACK.get(code, {}).get("governance_role"),
            "active_projects": proj_domain_count[code],
            "project_samples": proj_by_domain[code][:3],  # 前 3 个项目
            "light_distribution": light_dist,
            "signal_total": sig_total,
            "risk_ratio": risk_ratio,
            "top_subjects": top_subjects,
            "last_signal_at": sig_last_at[code],
        })

    # 总览
    ready_count = len(ready)
    total_count = len(DOMAINS)
    landing_rate = round(ready_count / total_count, 3) if total_count else 0.0
    # 活跃项目 TOP 域
    top_by_projects = sorted(
        domain_cards, key=lambda x: x["active_projects"], reverse=True
    )[:5]

    return {
        "period": period,
        "generated_at": datetime.now().isoformat(),
        "overview": {
            "total_domains": total_count,
            "ready_count": ready_count,
            "reserved_count": total_count - ready_count,
            "landing_rate": landing_rate,
            "active_projects_total": active_proj_total,
            "light_total": {
                c: total_color.get(c, 0) for c in LIGHT_COLORS
            },
            "top_by_projects": [
                {
                    "code": x["code"],
                    "name_zh": x["name_zh"],
                    "active_projects": x["active_projects"],
                    "status": x["status"],
                }
                for x in top_by_projects
            ],
        },
        "rings": [
            {"key": "outcome", "label_zh": "结果圈", "label_en": "Outcome", "order": 1},
            {"key": "direct", "label_zh": "直接驱动", "label_en": "Direct Driver", "order": 2},
            {"key": "indirect", "label_zh": "间接驱动", "label_en": "Indirect Driver", "order": 3},
            {"key": "constraint", "label_zh": "约束圈", "label_en": "Constraint", "order": 4},
        ],
        "domains": domain_cards,
    }


__all__ = ["router"]
