"""CRM / SFE / AI查房 stub

对应架构师方案 v1.0_20260717 第 11.1 节企业源系统集成（4）CRM/SFE/AI查房：
- 提供：客户、会议、查房数据
- 函数：fetch_meetings / fetch_rounds / fetch_customers
- 字段：subject_id, period, meeting_count, meeting_quality_score,
        round_count, round_coverage_score, customer_count

会议与查房数据用于 D4 业务行为域（P:拜访频次 / Q:拜访质量 / R:覆盖率）
及招待费 v4.20 业绩得分的活动支撑证据。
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

def fetch_meetings(
    period: str,
    subject_ids: Optional[list[str]] = None,
) -> list[dict]:
    """获取代表月度会议数据

    用于 D4 业务行为域 Q:拜访质量 的输入。

    Args:
        period: 月份，如 "2026-06"
        subject_ids: 代表 id 列表；为 None 时使用默认 50 人

    Returns:
        list[dict]，每项含 subject_id / period / meeting_count
        / meeting_quality_score / meeting_hours
    """
    sids = subject_ids or _DEFAULT_SUBJECT_IDS
    logger.debug(f"crm_stub.fetch_meetings(period={period}, n={len(sids)})")
    rows: list[dict] = []
    for sid in sids:
        rng = _rng_for(period, sid, salt="crm_meeting")
        rows.append({
            "subject_id": sid,
            "period": period,
            "meeting_count": rng.randint(2, 30),
            "meeting_quality_score": round(rng.uniform(0.3, 0.95), 3),
            "meeting_hours": round(rng.uniform(4.0, 40.0), 1),
        })
    return rows


def fetch_rounds(
    period: str,
    subject_ids: Optional[list[str]] = None,
) -> list[dict]:
    """获取代表月度查房数据（AI 查房 + 现场查房）

    用于 D4 业务行为域 R:覆盖率 的输入。

    Args:
        period: 月份，如 "2026-06"
        subject_ids: 代表 id 列表；为 None 时使用默认 50 人

    Returns:
        list[dict]，每项含 subject_id / period / round_count
        / round_coverage_score / ai_round_count / onsite_round_count
    """
    sids = subject_ids or _DEFAULT_SUBJECT_IDS
    logger.debug(f"crm_stub.fetch_rounds(period={period}, n={len(sids)})")
    rows: list[dict] = []
    for sid in sids:
        rng = _rng_for(period, sid, salt="crm_round")
        total = rng.randint(5, 60)
        ai_round = rng.randint(0, total)
        rows.append({
            "subject_id": sid,
            "period": period,
            "round_count": total,
            "round_coverage_score": round(rng.uniform(0.3, 0.95), 3),
            "ai_round_count": ai_round,
            "onsite_round_count": total - ai_round,
        })
    return rows


def fetch_customers(
    period: str,
    subject_ids: Optional[list[str]] = None,
) -> list[dict]:
    """获取代表月度客户数据（分管医院/客户数）

    用于 D5 客户开发域 与 D4 覆盖率交叉校验。

    Args:
        period: 月份，如 "2026-06"
        subject_ids: 代表 id 列表；为 None 时使用默认 50 人

    Returns:
        list[dict]，每项含 subject_id / period / customer_count
        / hospital_count / active_customer_count
    """
    sids = subject_ids or _DEFAULT_SUBJECT_IDS
    logger.debug(f"crm_stub.fetch_customers(period={period}, n={len(sids)})")
    rows: list[dict] = []
    for sid in sids:
        rng = _rng_for(period, sid, salt="crm_customer")
        hospital_count = rng.randint(3, 25)
        rows.append({
            "subject_id": sid,
            "period": period,
            "customer_count": rng.randint(5, 50),
            "hospital_count": hospital_count,
            "active_customer_count": rng.randint(1, max(hospital_count, 1)),
        })
    return rows


__all__ = ["fetch_meetings", "fetch_rounds", "fetch_customers"]
