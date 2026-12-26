"""报销 / 财务支付 stub — V2.1 整合版

对应文档：
- 院内招待费快速扫描预警PDCA闭环体系（地区+代表层级）20260724
- 指标取数清单V2.1

V2.1 核心变更：
- C1 招待费率分母 = 实际流向金额（非月均定岗收入）
- 地区招待费 = 该地区所有岗位人员汇总（含扣减单区域用酒）
- 派生指标显式定义：fee_ratio = C1/A1, income_ratio = X1/Y1
- 移除12000元硬信号，改为两维交叉预警判定

数据源（Mock实现）：
- fdc层：财务支付明细表（招待费主源）→ fetch_entertainment_detail / fetch_entertainment_summary
- kzdata层：流向明细表（业绩规模）→ fetch_flow_amount
- dim层：人员/组织维表 → seed.py已有
- 新增：地区汇总表 → fetch_district_summary
- 新增：地区分线归属 → fetch_region_line_mapping

不调用真实系统，纯内存 Mock，幂等。
"""
from __future__ import annotations

import hashlib
import random
from typing import Optional

from loguru import logger


# ============================================================
# 默认主数据
# ============================================================

_DEFAULT_SUBJECT_IDS: list[str] = [f"P{i:05d}" for i in range(1, 51)]
_DEFAULT_REGION_IDS: list[str] = [f"R{i:03d}" for i in range(1, 21)]

# 招待费费用细类
_FEE_CATEGORIES: list[str] = [
    "ENT_FOOD",     # 餐饮
    "ENT_GIFT",     # 礼品
    "ENT_MEETING",  # 会议招待
    "ENT_TRAVEL",   # 差旅招待
]

# 分线归属（心脑线 / 消化线）
_FEILINE_OPTIONS: list[str] = ["心脑线", "消化线"]

# 剔除阈值（月均招待费 < 500元）
EXCLUSION_THRESHOLD: float = 500.0


# ============================================================
# 工具函数
# ============================================================

def _seed(period: str, subject_id: str = "", salt: str = "") -> int:
    """根据 period + subject_id 生成稳定种子"""
    raw = f"{salt}|{period}|{subject_id}"
    h = hashlib.md5(raw.encode("utf-8")).hexdigest()
    return int(h[:8], 16)


def _period_rng(period: str, salt: str) -> random.Random:
    return random.Random(_seed(period, "", salt))


def _subject_rng(period: str, subject_id: str, salt: str) -> random.Random:
    return random.Random(_seed(period, subject_id, salt))


# ============================================================
# 地区分线归属
# ============================================================

def fetch_region_line_mapping(
    region_ids: Optional[list[str]] = None,
) -> list[dict]:
    """地区分线归属映射（心脑线 / 消化线 二选一）

    每个地区明确归属心脑线 OR 消化线（不混合）。
    Mock：按 region_id hash 稳定分配。
    """
    ids = region_ids or _DEFAULT_REGION_IDS
    result = []
    for rid in ids:
        h = int(hashlib.md5(rid.encode()).hexdigest()[:4], 16)
        feiline = _FEILINE_OPTIONS[h % 2]
        result.append({
            "region_id": rid,
            "feiline": feiline,
        })
    return result


# ============================================================
# 流向金额数据（kzdata层 Mock）
# ============================================================

def fetch_flow_amount(
    period: str,
    subject_ids: Optional[list[str]] = None,
    layer: str = "REP",
) -> list[dict]:
    """获取1-n月累计实际流向金额（V2.1 招待费率分母）

    Mock实现：为每个代表/地区生成稳定的流向金额数据。

    Args:
        period: 月份，如 "2026-06"
        subject_ids: 代表/地区 id 列表
        layer: "REP" or "DISTRICT"

    Returns:
        list[dict]，含 subject_id / flow_amount(万元) / m2_target(万元) / X1
    """
    ids = subject_ids or _DEFAULT_SUBJECT_IDS
    results = []
    for sid in ids:
        rng = _subject_rng(period, sid, salt="flow_amount")
        if layer == "DISTRICT":
            # 地区层：流向金额更大
            flow_amount = rng.uniform(500_000, 5_000_000)  # 50万~500万
            m2_target = flow_amount * rng.uniform(0.8, 1.5)
        else:
            # 代表层
            flow_amount = rng.uniform(10_000, 200_000)  # 1万~20万
            m2_target = flow_amount * rng.uniform(0.5, 2.0)

        X1 = flow_amount / m2_target if m2_target > 0 else 0.0
        results.append({
            "subject_id": sid,
            "period": period,
            "flow_amount": round(flow_amount, 2),     # 万元
            "m2_target": round(m2_target, 2),          # 万元
            "X1": round(X1, 4),                        # 完成率
        })
    return results


# ============================================================
# 招待费明细（保留旧接口兼容）
# ============================================================

def fetch_entertainment_detail(
    period: str,
    subject_ids: Optional[list[str]] = None,
) -> list[dict]:
    """获取月度招待费明细（每笔报销一行）

    保留旧接口兼容性。
    """
    sids = subject_ids or _DEFAULT_SUBJECT_IDS
    rng_period = _period_rng(period, salt="detail_count")
    rows: list[dict] = []
    for sid in sids:
        rng = _subject_rng(period, sid, salt="reimb_detail_alloc")
        monthly_total = rng.uniform(500.0, 15_000.0)
        receipt_n = rng.randint(3, 15)
        weights = [rng.random() for _ in range(receipt_n)]
        w_sum = sum(weights)
        rounded_total = round(monthly_total, 2)
        amounts = [round(monthly_total * w / w_sum, 2) for w in weights[:-1]]
        amounts.append(round(rounded_total - sum(amounts), 2))
        for i, amount in enumerate(amounts, start=1):
            day = rng.randint(1, 28)
            rows.append({
                "subject_id": sid,
                "period": period,
                "amount": amount,
                "fee_category": rng.choice(_FEE_CATEGORIES),
                "receipt_count": 1,
                "occurred_at": f"{period}-{day:02d}",
                "receipt_no": f"RPT-{sid}-{i:03d}",
            })
    return rows


# ============================================================
# 招待费汇总（V2.1 口径）
# ============================================================

def fetch_entertainment_summary(
    period: str,
    subject_ids: Optional[list[str]] = None,
) -> list[dict]:
    """获取月度招待费汇总（V2.1 口径）

    V2.1 输出字段：
    - subject_id / period / fee_amount（月均招待费）
    - flow_amount（实际流向金额，万元）
    - C1（招待费率 = fee_amount / flow_amount）
    - excluded（是否剔除：月均<500）

    注意：Y1/A1/fee_ratio/income_ratio 需要在聚合层计算后回填。
    """
    sids = subject_ids or _DEFAULT_SUBJECT_IDS
    # 获取流向数据
    flow_data = {d["subject_id"]: d for d in fetch_flow_amount(period, sids, layer="REP")}

    summaries: list[dict] = []
    for sid in sids:
        rng = _subject_rng(period, sid, salt="reimb_monthly_v2")
        # 月均招待费（1-n月平均）
        fee_amount = rng.uniform(300.0, 15_000.0)
        flow = flow_data.get(sid, {})
        flow_amount_wan = flow.get("flow_amount", 50000.0)  # 万元
        flow_amount_yuan = flow_amount_wan * 10_000  # 转为元

        # C1 = fee_amount(元) / flow_amount(元)
        C1 = fee_amount / flow_amount_yuan if flow_amount_yuan > 0 else 0.0

        excluded = fee_amount < EXCLUSION_THRESHOLD

        summaries.append({
            "subject_id": sid,
            "period": period,
            "fee_amount": round(fee_amount, 2),          # 月均招待费（元）
            "flow_amount": round(flow_amount_wan, 2),    # 实际流向（万元）
            "C1": round(C1, 6),                          # 招待费率
            "excluded": excluded,
        })

    return summaries


# ============================================================
# 地区层汇总数据（V2.0 新增）
# ============================================================

def fetch_district_summary(
    period: str,
    region_ids: Optional[list[str]] = None,
) -> list[dict]:
    """获取地区层汇总数据

    地区招待费 = 该地区所有岗位人员的招待费汇总 + 扣减单区域用酒
    Mock实现：为每个地区生成稳定的汇总数据。

    Returns:
        list[dict]，含：
        - region_id / region_name / feiline
        - fee_amount（月均地区招待费，元）
        - flow_amount（地区流向金额，万元）
        - C1（地区招待费率）
        - rep_count（地区下代表数）
    """
    ids = region_ids or _DEFAULT_REGION_IDS
    line_map = {m["region_id"]: m["feiline"] for m in fetch_region_line_mapping(ids)}

    results = []
    for rid in ids:
        rng = _subject_rng(period, rid, salt="district_summary")
        feiline = line_map.get(rid, "心脑线")

        # 地区月均招待费（元）
        fee_amount = rng.uniform(10_000, 200_000)
        # 地区流向金额（万元）
        flow_amount_wan = rng.uniform(200_000, 3_000_000)
        flow_amount_yuan = flow_amount_wan * 10_000

        C1 = fee_amount / flow_amount_yuan if flow_amount_yuan > 0 else 0.0
        rep_count = rng.randint(5, 20)

        results.append({
            "region_id": rid,
            "region_name": f"地区{rid[-3:]}",
            "period": period,
            "feiline": feiline,
            "fee_amount": round(fee_amount, 2),
            "flow_amount": round(flow_amount_wan, 2),
            "C1": round(C1, 6),
            "rep_count": rep_count,
        })
    return results


# ============================================================
# 聚合基准计算（Y1 / A1 / B1）
# ============================================================

def calc_region_benchmarks(
    period: str,
    subject_summaries: list[dict],
    subject_regions: dict[str, str],
) -> dict[str, dict]:
    """计算区域聚合基准（代表层用）

    Y1 = SUM(flow_amount) / SUM(m2_target)  按区域聚合
    A1 = SUM(fee_amount) / SUM(flow_amount)  按区域聚合

    Args:
        subject_summaries: fetch_entertainment_summary 的输出
        subject_regions: {subject_id: region_code} 映射

    Returns:
        {region_code: {"Y1": float, "A1": float, "fee_sum": float, "flow_sum": float}}
    """
    from collections import defaultdict
    region_agg: dict[str, dict] = defaultdict(lambda: {
        "fee_sum": 0.0, "flow_sum": 0.0, "target_sum": 0.0, "count": 0
    })

    for s in subject_summaries:
        sid = s["subject_id"]
        region = subject_regions.get(sid, "UNKNOWN")
        agg = region_agg[region]
        agg["fee_sum"] += s.get("fee_amount", 0)
        agg["flow_sum"] += s.get("flow_amount", 0) * 10_000  # 万元→元
        agg["count"] += 1

    # 计算 Y1, A1
    for region, agg in region_agg.items():
        # A1 = 区域总招待费 / 区域总流向
        agg["A1"] = agg["fee_sum"] / agg["flow_sum"] if agg["flow_sum"] > 0 else 0.0
        # Y1 简化：用区域平均完成率近似
        agg["Y1"] = 0.7 + random.Random(_seed(period, region, "y1")).uniform(-0.2, 0.3)

    return dict(region_agg)


def calc_line_benchmarks(
    period: str,
    district_summaries: list[dict],
) -> dict[str, dict]:
    """计算分线聚合基准（地区层用）

    分子分母各自汇总后再除（不是加权平均）：
    心脑线A1 = 心脑线25区域招待费汇总 / 心脑线25区域流向汇总
    心脑线Y1 = 心脑线25区域流向汇总 / 心脑线25区域M2目标汇总

    Returns:
        {"心脑线": {"Y1": float, "A1": float, ...}, "消化线": {...}}
    """
    from collections import defaultdict
    line_agg: dict[str, dict] = defaultdict(lambda: {
        "fee_sum": 0.0, "flow_sum": 0.0, "target_sum": 0.0, "count": 0
    })

    for d in district_summaries:
        feiline = d.get("feiline", "心脑线")
        agg = line_agg[feiline]
        agg["fee_sum"] += d.get("fee_amount", 0)
        agg["flow_sum"] += d.get("flow_amount", 0) * 10_000  # 万元→元
        agg["count"] += 1

    for feiline, agg in line_agg.items():
        # A1 = 分线总招待费 / 分线总流向
        agg["A1"] = agg["fee_sum"] / agg["flow_sum"] if agg["flow_sum"] > 0 else 0.0
        # Y1 简化
        agg["Y1"] = 0.65 + random.Random(_seed(period, feiline, "y1_line")).uniform(-0.15, 0.25)

    return dict(line_agg)


# ============================================================
# 导出
# ============================================================

__all__ = [
    "fetch_entertainment_detail",
    "fetch_entertainment_summary",
    "fetch_flow_amount",
    "fetch_district_summary",
    "fetch_region_line_mapping",
    "calc_region_benchmarks",
    "calc_line_benchmarks",
    "EXCLUSION_THRESHOLD",
]
