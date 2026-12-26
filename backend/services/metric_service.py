"""指标计算服务 - D2 费用 + D2.ENT 招待费专项

架构师方案 6.4 首期专项规则族（招待费聚焦）：
- D2 费用：Y / X（费用 / 收入 = 费率）
- D2.ENT 招待费：业绩得分(55) + 费用得分(45) = 100

附件5 v4.20 关键规则：
- 业绩分组（v4.16）：X1 vs Y1 vs Z1 → 🟢🟡🔴三组
- 费用分组（v4.17）：C1 vs A1 vs B1 → 🔴🟡🟢三组
- 业绩得分公式：组基础分 + 区间宽度 × (1 - 百分位分/100)
- 累计月份：有效月份数参数化（不固定除以 5，架构师裁决第 11 项）
"""
from __future__ import annotations

import json
import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from loguru import logger

from models.database import db_conn


# ============================================================
# D2 费用健康度
# ============================================================

@dataclass
class D2Input:
    """D2 费用健康度输入"""
    fee: float  # 费用 Y
    revenue: float  # 收入 X
    target_rate: float = 0.02  # 目标费率 2%


def calc_d2_rate(inp: D2Input) -> dict[str, Any]:
    """D2 费率 = Y / X"""
    if inp.revenue <= 0:
        return {"domain": "D2", "fee_rate": None, "color": "BLACK", "reason": "收入为 0"}
    rate = inp.fee / inp.revenue
    # 灯色：<= target_rate 绿；<= 1.5x target 黄；<= 2x target 红；> 2x target 黑
    if rate <= inp.target_rate:
        color = "GREEN"
    elif rate <= inp.target_rate * 1.5:
        color = "YELLOW"
    elif rate <= inp.target_rate * 2.0:
        color = "RED"
    else:
        color = "BLACK"
    return {
        "domain": "D2",
        "fee_rate": round(rate, 6),
        "fee": inp.fee,
        "revenue": inp.revenue,
        "target_rate": inp.target_rate,
        "color": color,
    }


# ============================================================
# D2.ENT 招待费 v4.20（核心算法）
# ============================================================

# 业绩组基础分区间（满分 55）
PERF_GROUP_RANGES = {
    "GREEN":  (40, 15),   # 40 ~ 55，区间宽度 15
    "YELLOW": (15, 25),   # 15 ~ 40，区间宽度 25
    "RED":    (0, 15),    # 0 ~ 15，区间宽度 15
}

# 费用组基础分区间（满分 45）
FEE_GROUP_RANGES = {
    "GREEN":  (32, 13),   # 32 ~ 45
    "YELLOW": (13, 19),   # 13 ~ 32
    "RED":    (0, 13),    # 0 ~ 13
}


@dataclass
class EntertainmentInput:
    """招待费评分输入（附件5 v4.16 + v4.17 + v4.20）"""
    person_id: str
    business_line: str  # 消化 / 心脑
    # 业绩组输入
    x1: float  # 个人 M2 目标收入进度
    y1: float  # 区域 M2 目标收入进度
    z1: float  # 全国同线 M2 目标收入进度
    m: float   # 1-n 月完成流向金额（万元）
    n: float   # 1-n 月完成流向增长率（%）
    # 费用组输入
    c1: float  # 个人月均招待费率
    a1: float  # 区域月均招待费率
    b1: float  # 全国同线月均招待费率
    fee_amount: float  # 个人月均招待费金额（万元）
    # 组内排名数据（百分位 0-1，越小越好）
    perf_rank_percentile: float  # 业绩 W3 排名百分位（0=最好）
    fee_rank_percentile: float   # 费用 W3_1 排名百分位（0=最好）
    # 有效月份
    valid_months: int = 5  # v4.20 改为参数化，不再固定 5


def classify_perf_group(x1: float, y1: float, z1: float) -> str:
    """业绩分组（v4.16）"""
    if x1 > y1 and x1 > z1:
        return "GREEN"
    if x1 < z1 and x1 < y1:
        return "RED"
    return "YELLOW"


def classify_fee_group(c1: float, a1: float, b1: float) -> str:
    """费用分组（v4.17）"""
    if c1 > 1.3 * a1 and c1 > 1.3 * b1:
        return "RED"
    if c1 < 0.7 * a1 and c1 < 0.7 * b1:
        return "GREEN"
    return "YELLOW"


def calc_perf_score(group: str, rank_percentile: float) -> float:
    """业绩得分（满分 55）

    公式：组最低分 + 区间宽度 × (1 - 百分位分/100)
    百分位分越小（排名越靠前），得分越高
    """
    base, width = PERF_GROUP_RANGES[group]
    score = base + width * (1 - rank_percentile)
    return round(max(0.0, min(55.0, score)), 2)


def calc_fee_score(group: str, rank_percentile: float) -> float:
    """费用得分（满分 45）"""
    base, width = FEE_GROUP_RANGES[group]
    score = base + width * (1 - rank_percentile)
    return round(max(0.0, min(45.0, score)), 2)


def calc_entertainment(inp: EntertainmentInput) -> dict[str, Any]:
    """招待费综合评分（v4.20）

    流程：
    1. 业绩分组 → 业绩得分（0-55）
    2. 费用分组 → 费用得分（0-45）
    3. 综合得分 = 业绩 + 费用（0-100）
    4. 分类：🔴风险(业绩红+费用红) / ⚠️关注(费用红+业绩黄+后20%) / 其他不输出
    """
    perf_group = classify_perf_group(inp.x1, inp.y1, inp.z1)
    fee_group = classify_fee_group(inp.c1, inp.a1, inp.b1)

    perf_score = calc_perf_score(perf_group, inp.perf_rank_percentile)
    fee_score = calc_fee_score(fee_group, inp.fee_rank_percentile)
    total_score = round(perf_score + fee_score, 2)

    # v4.18 简化分类
    classification = "NONE"
    response_level = None
    feedback_required = False
    if perf_group == "RED" and fee_group == "RED":
        classification = "RISK"
        response_level = "P0"
        feedback_required = True
    elif (fee_group == "RED" and perf_group == "YELLOW"
          and inp.perf_rank_percentile >= 0.80):
        classification = "CONCERN"
        response_level = "P1"
        feedback_required = True

    return {
        "domain": "D2.ENT",
        "person_id": inp.person_id,
        "business_line": inp.business_line,
        "perf_group": perf_group,
        "fee_group": fee_group,
        "perf_score": perf_score,
        "fee_score": fee_score,
        "total_score": total_score,
        "classification": classification,
        "response_level": response_level,
        "feedback_required": feedback_required,
        "valid_months": inp.valid_months,
        "factors": {
            "x1": inp.x1, "y1": inp.y1, "z1": inp.z1,
            "c1": inp.c1, "a1": inp.a1, "b1": inp.b1,
            "m": inp.m, "n": inp.n,
            "fee_amount": inp.fee_amount,
        },
    }


# ============================================================
# 指标快照持久化
# ============================================================

def save_metric_snapshot(
    run_id: Optional[str],
    subject_id: str,
    metric_id: str,
    period: str,
    value: float,
    lineage: Optional[dict[str, Any]] = None,
    source_batch_id: Optional[str] = None,
    formula_version: str = "1.0.0",
    org_snapshot_id: Optional[str] = None,
    time_grain: str = "MONTH",
) -> str:
    """保存指标快照"""
    snap_id = f"ms_{uuid.uuid4().hex[:12]}"
    with db_conn() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO metric_snapshot
            (id, run_id, subject_id, metric_id, period, value, lineage,
             source_batch_id, formula_version, org_snapshot_id, time_grain)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            snap_id, run_id, subject_id, metric_id, period, value,
            json.dumps(lineage or {}, ensure_ascii=False, default=str),
            source_batch_id, formula_version, org_snapshot_id, time_grain,
        ))
    return snap_id


def get_metric_snapshots(
    subject_id: Optional[str] = None,
    metric_id: Optional[str] = None,
    period: Optional[str] = None,
    run_id: Optional[str] = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """查询指标快照"""
    sql = "SELECT * FROM metric_snapshot WHERE 1=1"
    params = []
    if subject_id:
        sql += " AND subject_id = ?"
        params.append(subject_id)
    if metric_id:
        sql += " AND metric_id = ?"
        params.append(metric_id)
    if period:
        sql += " AND period = ?"
        params.append(period)
    if run_id:
        sql += " AND run_id = ?"
        params.append(run_id)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)

    with db_conn() as conn:
        cur = conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]


def get_metric_lineage(metric_id: str) -> dict[str, Any]:
    """查询指标口径与血缘"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM metric_definition WHERE id = ? OR metric_code = ?",
            (metric_id, metric_id)
        )
        row = cur.fetchone()
        if not row:
            return {}
        return dict(row)
