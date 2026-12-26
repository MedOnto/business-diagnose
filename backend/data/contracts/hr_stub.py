"""HR / 定岗台账 stub

对应架构师方案 v1.0_20260717 第 11.1 节企业源系统集成（5）HR/定岗台账：
- 提供：人员与分管关系
- 函数：fetch_employees / fetch_positions / fetch_org_tree
- 字段：person_id, employee_id, name, position_type, org_id,
        joined_at, left_at, manager_id

岗位变更采用 SCD2 有效期模型（valid_from / valid_to / is_current），
解决调岗/离职/借调带来的组织快照绑定问题。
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

_DEFAULT_PERSON_IDS: list[str] = [f"P{i:05d}" for i in range(1, 51)]

_POSITION_TYPES: list[str] = [
    "医药代表",
    "医药代表-YK",
    "地区经理",
    "区域经理",
    "大区经理",
]

# 组织树：4 大区 / 24 区域 / 192 地区（与 seed.py 对齐）
_BIG_REGIONS: list[tuple[str, str, str]] = [
    ("BR_EAST", "华东大区", "消化"),
    ("BR_SOUTH", "华南大区", "消化"),
    ("BR_NORTH", "华北大区", "心脑"),
    ("BR_WEST", "西部大区", "心脑"),
]


# ============================================================
# 工具函数
# ============================================================

def _seed(subject_id: str, salt: str = "") -> int:
    """根据 subject_id 生成稳定种子（HR 主数据与 period 无关）"""
    raw = f"{salt}|{subject_id}"
    h = hashlib.md5(raw.encode("utf-8")).hexdigest()
    return int(h[:8], 16)


def _rng_for(subject_id: str, salt: str) -> random.Random:
    return random.Random(_seed(subject_id, salt))


def _org_id_for(level: str, idx: int) -> str:
    """稳定的组织 id 生成（与 seed.py 风格不同，简化为前缀+索引）"""
    return f"ORG_{level}_{idx:04d}"


# ============================================================
# 主函数
# ============================================================

def fetch_employees(
    subject_ids: Optional[list[str]] = None,
) -> list[dict]:
    """获取人员主数据

    Args:
        subject_ids: 人员 id 列表；为 None 时使用默认 50 人

    Returns:
        list[dict]，每项含 person_id / employee_id / name / position_type
        / org_id / joined_at / left_at / manager_id / business_line
    """
    sids = subject_ids or _DEFAULT_PERSON_IDS
    logger.debug(f"hr_stub.fetch_employees(n={len(sids)})")
    rows: list[dict] = []
    for sid in sids:
        rng = _rng_for(sid, salt="hr_emp")
        is_yk = rng.random() < 0.33
        position_type = "医药代表-YK" if is_yk else "医药代表"
        br = rng.choice(_BIG_REGIONS)
        rows.append({
            "person_id": sid,
            "employee_id": f"E{int(sid[1:]):05d}",
            "name": f"代表{sid[1:]}",
            "position_type": position_type,
            "org_id": _org_id_for("DIST", rng.randint(1, 192)),
            "joined_at": f"20{rng.randint(18, 24)}-{rng.randint(1, 12):02d}-01",
            "left_at": None,  # 在职
            "manager_id": f"P{rng.randint(1, 50):05d}",
            "business_line": br[2],
        })
    return rows


def fetch_positions(
    subject_ids: Optional[list[str]] = None,
) -> list[dict]:
    """获取定岗关系（SCD2 有效期模型）

    一个人员可能有多条历史岗位记录，仅 is_current=1 为当前生效。

    Args:
        subject_ids: 人员 id 列表；为 None 时使用默认 50 人

    Returns:
        list[dict]，每项含 person_id / org_id / position_code
        / hospital_ids / product_ids / valid_from / valid_to / is_current
    """
    sids = subject_ids or _DEFAULT_PERSON_IDS
    logger.debug(f"hr_stub.fetch_positions(n={len(sids)})")
    rows: list[dict] = []
    for sid in sids:
        rng = _rng_for(sid, salt="hr_pos")
        # 历史 1~2 条 + 1 条当前
        history_count = rng.randint(0, 2)
        for i in range(history_count + 1):
            is_current = 1 if i == history_count else 0
            valid_from = f"20{rng.randint(18, 23)}-{rng.randint(1, 12):02d}-01"
            valid_to = None if is_current else f"20{rng.randint(20, 24)}-{rng.randint(1, 12):02d}-01"
            rows.append({
                "person_id": sid,
                "org_id": _org_id_for("DIST", rng.randint(1, 192)),
                "position_code": rng.choice(_POSITION_TYPES),
                "hospital_ids": [f"H{rng.randint(1, 200):05d}" for _ in range(rng.randint(1, 5))],
                "product_ids": [rng.choice(["P_XINSI", "P_DIGEST_A", "P_DIGEST_B", "P_HEART_A"])],
                "valid_from": valid_from,
                "valid_to": valid_to,
                "is_current": is_current,
            })
    return rows


def fetch_org_tree() -> list[dict]:
    """获取组织树（大区 → 区域 → 地区 三层）

    Returns:
        list[dict]，每项含 org_id / org_code / name / org_level
        / parent_id / business_line / status
    """
    logger.debug("hr_stub.fetch_org_tree()")
    rows: list[dict] = []
    region_per_br = 6
    district_per_region = 8
    for br_idx, (br_code, br_name, br_line) in enumerate(_BIG_REGIONS, start=1):
        br_id = _org_id_for("BR", br_idx)
        rows.append({
            "org_id": br_id,
            "org_code": br_code,
            "name": br_name,
            "org_level": "BIG_REGION",
            "parent_id": None,
            "business_line": br_line,
            "status": "ACTIVE",
        })
        for r_idx in range(1, region_per_br + 1):
            r_code = f"R_{br_code}_{r_idx:02d}"
            r_id = _org_id_for("REG", (br_idx - 1) * region_per_br + r_idx)
            rows.append({
                "org_id": r_id,
                "org_code": r_code,
                "name": f"{br_name}-区域{r_idx}",
                "org_level": "REGION",
                "parent_id": br_id,
                "business_line": br_line,
                "status": "ACTIVE",
            })
            for d_idx in range(1, district_per_region + 1):
                d_code = f"D_{r_code}_{d_idx:02d}"
                d_global_idx = (br_idx - 1) * region_per_br * district_per_region + (r_idx - 1) * district_per_region + d_idx
                d_id = _org_id_for("DIST", d_global_idx)
                rows.append({
                    "org_id": d_id,
                    "org_code": d_code,
                    "name": f"{br_name}-区域{r_idx}-地区{d_idx}",
                    "org_level": "DISTRICT",
                    "parent_id": r_id,
                    "business_line": br_line,
                    "status": "ACTIVE",
                })
    return rows


__all__ = ["fetch_employees", "fetch_positions", "fetch_org_tree"]
