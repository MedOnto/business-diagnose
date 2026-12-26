"""帆软 / 镜像数仓 stub

对应架构师方案 v1.0_20260717 第 11.1 节企业源系统集成（2）帆软/镜像数仓：
- 提供：C2/C3 财务数据
- 函数：fetch_c2 / fetch_c3
- 字段：subject_id, period, c2_value, c3_value

C2 为业务侧财务口径费用，C3 为财务侧实付口径费用，
二者差异用于招待费 v4.20 业绩/费用得分的财务交叉校验。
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


# ============================================================
# 工具函数
# ============================================================

def _seed(period: str, subject_id: str, salt: str = "") -> int:
    """根据 period + subject_id 生成稳定种子"""
    raw = f"{salt}|{period}|{subject_id}"
    h = hashlib.md5(raw.encode("utf-8")).hexdigest()
    return int(h[:8], 16)


def _rng_for(period: str, subject_id: str, salt: str) -> random.Random:
    return random.Random(_seed(period, subject_id, salt))


# ============================================================
# 主函数
# ============================================================

def fetch_c2(
    period: str,
    subject_ids: Optional[list[str]] = None,
) -> list[dict]:
    """获取代表月度 C2 业务口径费用数据

    C2 = 业务侧登记的费用（含预提/未付），用于招待费业绩得分校验。

    Args:
        period: 月份，如 "2026-06"
        subject_ids: 代表 id 列表；为 None 时使用默认 50 人

    Returns:
        list[dict]，每项含 subject_id / period / c2_value / fee_category
    """
    sids = subject_ids or _DEFAULT_SUBJECT_IDS
    logger.debug(f"fin_stub.fetch_c2(period={period}, n={len(sids)})")
    rows: list[dict] = []
    for sid in sids:
        rng = _rng_for(period, sid, salt="fin_c2")
        rows.append({
            "subject_id": sid,
            "period": period,
            "c2_value": round(rng.uniform(1_000.0, 15_000.0), 2),
            "fee_category": rng.choice(["ENT", "DEV", "TRAVEL"]),
        })
    return rows


def fetch_c3(
    period: str,
    subject_ids: Optional[list[str]] = None,
) -> list[dict]:
    """获取代表月度 C3 财务实付口径费用数据

    C3 = 财务侧实付费用，与 C2 差异反映预提/未付金额，
    用于招待费 v4.20 费用得分（v4.17）的财务对账。

    Args:
        period: 月份，如 "2026-06"
        subject_ids: 代表 id 列表；为 None 时使用默认 50 人

    Returns:
        list[dict]，每项含 subject_id / period / c3_value / paid_at
    """
    sids = subject_ids or _DEFAULT_SUBJECT_IDS
    logger.debug(f"fin_stub.fetch_c3(period={period}, n={len(sids)})")
    rows: list[dict] = []
    for sid in sids:
        rng = _rng_for(period, sid, salt="fin_c3")
        # C3 一般略低于 C2（部分未付）
        c2_rng = _rng_for(period, sid, salt="fin_c2")
        c2_val = rng.uniform(1_000.0, 15_000.0)
        c3_val = c2_val * rng.uniform(0.7, 1.0)
        rows.append({
            "subject_id": sid,
            "period": period,
            "c3_value": round(c3_val, 2),
            "paid_at": f"{period}-15",
        })
    return rows


__all__ = ["fetch_c2", "fetch_c3"]
