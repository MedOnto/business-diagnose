"""云平台 / 数智云 stub

对应架构师方案 v1.0_20260717 第 11.1 节企业源系统集成（1）云平台/数智云：
- 提供：流向、收入(M2)、开发数据
- 函数：fetch_revenue / fetch_flow / fetch_development
- 字段：subject_id, period, revenue, target_revenue, product_id, hospital_id, flow_count

不调用真实系统，纯内存 Mock。基于 period + subject_id 稳定生成，保证幂等。
"""
from __future__ import annotations

import hashlib
import random
from typing import Optional

from loguru import logger


# ============================================================
# 默认主数据（Mock）
# ============================================================

# 默认代表 50 人（与 seed.py 中 P00001..P05000 对齐）
_DEFAULT_SUBJECT_IDS: list[str] = [f"P{i:05d}" for i in range(1, 51)]

# 品种与医院样本
_PRODUCT_IDS: list[str] = ["P_XINSI", "P_DIGEST_A", "P_DIGEST_B", "P_HEART_A"]
_HOSPITAL_IDS: list[str] = [f"H{i:05d}" for i in range(1, 201)]


# ============================================================
# 工具函数
# ============================================================

def _seed(period: str, subject_id: str, salt: str = "") -> int:
    """根据 period + subject_id 生成稳定种子（hashlib，跨进程稳定）"""
    raw = f"{salt}|{period}|{subject_id}"
    h = hashlib.md5(raw.encode("utf-8")).hexdigest()
    return int(h[:8], 16)


def _rng_for(period: str, subject_id: str, salt: str) -> random.Random:
    """返回单代表单指标的稳定 RNG"""
    return random.Random(_seed(period, subject_id, salt))


# ============================================================
# 主函数
# ============================================================

def fetch_revenue(
    period: str,
    subject_ids: Optional[list[str]] = None,
) -> list[dict]:
    """获取代表月度收入与目标收入（M2 口径）

    Args:
        period: 月份，如 "2026-06"
        subject_ids: 代表 id 列表；为 None 时使用默认 50 人

    Returns:
        list[dict]，每项含 subject_id / period / revenue / target_revenue
        / product_id / hospital_id
    """
    sids = subject_ids or _DEFAULT_SUBJECT_IDS
    logger.debug(f"cloud_stub.fetch_revenue(period={period}, n={len(sids)})")
    rows: list[dict] = []
    for sid in sids:
        rng = _rng_for(period, sid, salt="cloud_revenue")
        target = rng.uniform(80_000.0, 200_000.0)
        actual_rate = rng.uniform(0.5, 1.3)
        rows.append({
            "subject_id": sid,
            "period": period,
            "revenue": round(target * actual_rate, 2),
            "target_revenue": round(target, 2),
            "product_id": rng.choice(_PRODUCT_IDS),
            "hospital_id": rng.choice(_HOSPITAL_IDS),
        })
    return rows


def fetch_flow(
    period: str,
    subject_ids: Optional[list[str]] = None,
) -> list[dict]:
    """获取代表月度流向数据（流向次数 / 覆盖医院数）

    Args:
        period: 月份，如 "2026-06"
        subject_ids: 代表 id 列表；为 None 时使用默认 50 人

    Returns:
        list[dict]，每项含 subject_id / period / flow_count
        / hospital_covered / product_id
    """
    sids = subject_ids or _DEFAULT_SUBJECT_IDS
    logger.debug(f"cloud_stub.fetch_flow(period={period}, n={len(sids)})")
    rows: list[dict] = []
    for sid in sids:
        rng = _rng_for(period, sid, salt="cloud_flow")
        rows.append({
            "subject_id": sid,
            "period": period,
            "flow_count": rng.randint(20, 400),
            "hospital_covered": rng.randint(3, 25),
            "product_id": rng.choice(_PRODUCT_IDS),
        })
    return rows


def fetch_development(
    period: str,
    subject_ids: Optional[list[str]] = None,
) -> list[dict]:
    """获取代表月度开发数据（进院 / 激活 / 开发投入）

    对应 D5 域：A=进院率 / B=开发速度 / C=激活率 / D=ROI 的输入源。

    Args:
        period: 月份，如 "2026-06"
        subject_ids: 代表 id 列表；为 None 时使用默认 50 人

    Returns:
        list[dict]，每项含 subject_id / period / entered_hospital_count
        / target_hospital_count / activated_hospital_count / dev_cost
    """
    sids = subject_ids or _DEFAULT_SUBJECT_IDS
    logger.debug(f"cloud_stub.fetch_development(period={period}, n={len(sids)})")
    rows: list[dict] = []
    for sid in sids:
        rng = _rng_for(period, sid, salt="cloud_dev")
        target_h = rng.randint(3, 10)
        entered_h = rng.randint(0, target_h)
        activated_h = rng.randint(0, max(entered_h, 1))
        rows.append({
            "subject_id": sid,
            "period": period,
            "entered_hospital_count": entered_h,
            "target_hospital_count": target_h,
            "activated_hospital_count": activated_h,
            "dev_cost": round(rng.uniform(5_000.0, 30_000.0), 2),
        })
    return rows


__all__ = ["fetch_revenue", "fetch_flow", "fetch_development"]
