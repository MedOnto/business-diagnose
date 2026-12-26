"""测试素多层级诊断 - 标杆医院信号反查服务

P1-2 修复：原 XHS.MULTI.REGION.V1 规则的 benchmarkHospitalSignal 仅作为字符串
参数注入，未与实体关联。修复方案：

1. collect_benchmark_signal(region_id, run_id) → 反查本区域下辖标杆医院的异常信号
2. 异常标准：标杆医院 subject_id 在 diagnostic_signal 表中有 RED/BLACK 颜色
3. 通过 run_id JOIN diagnostic_run 获取 period（diagnostic_signal 表无 period 列）
4. 输出 ABNORMAL / NORMAL / null

层级穿透关系（自上而下）：
    REGION  ← DISTRICT  ← PERSON
       ↓
    HOSPITAL（标杆医院 is_benchmark=1，独立诊断，异常时穿透到所属 REGION）
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from loguru import logger

from models.database import db_conn


# ============================================================
# 信号收集
# ============================================================

def collect_benchmark_signal(
    region_id: str,
    run_id: str,
) -> dict[str, Any]:
    """反查本区域下辖标杆医院异常信号

    实体穿透逻辑（修正：diagnostic_signal 表无 period 列，通过 run_id JOIN diagnostic_run）：
    - region_id（organization.id, org_level=REGION）
    - 用递归 CTE 找到 region 下所有 DISTRICT
    - JOIN subject（HOSPITAL 类型, hospital_id 关联到 hospital.is_benchmark=1）
    - JOIN diagnostic_signal（color IN ('RED','BLACK') AND run_id=?）

    Returns:
        {
            "benchmarkHospitalSignal": "ABNORMAL" | "NORMAL" | None,
            "abnormalCount": int,         # 异常标杆医院数
            "totalBenchmarkCount": int,    # 下辖标杆医院总数
            "benchmarkSubjects": [str],   # 异常标杆医院的 subject_id 列表
        }
    """
    with db_conn() as conn:
        cur = conn.execute(
            """
            WITH RECURSIVE region_tree AS (
                SELECT id, org_level FROM organization WHERE id = ?
                UNION ALL
                SELECT o.id, o.org_level FROM organization o
                JOIN region_tree rt ON o.parent_id = rt.id
            )
            SELECT s.id AS subject_id,
                   s.hospital_id,
                   ds.color AS signal_color
            FROM subject s
            JOIN hospital h ON s.hospital_id = h.id
            LEFT JOIN diagnostic_signal ds
                ON ds.subject_id = s.id
                AND ds.run_id = ?
                AND ds.color IN ('RED', 'BLACK')
            WHERE s.subject_type = 'HOSPITAL'
              AND h.is_benchmark = 1
              AND s.org_id IN (SELECT id FROM region_tree)
            ORDER BY s.id
            """,
            (region_id, run_id),
        )
        rows = [dict(r) for r in cur.fetchall()]

    abnormal_subjects = [r["subject_id"] for r in rows if r.get("signal_color")]
    total = len(rows)
    abnormal = len(abnormal_subjects)

    if total == 0:
        signal: Optional[str] = None  # 无标杆医院
    elif abnormal > 0:
        signal = "ABNORMAL"
    else:
        signal = "NORMAL"

    return {
        "benchmarkHospitalSignal": signal,
        "abnormalCount": abnormal,
        "totalBenchmarkCount": total,
        "benchmarkSubjects": abnormal_subjects,
    }


def collect_district_signal(
    district_id: str,
    run_id: str,
) -> dict[str, Any]:
    """反查本地区下辖代表异常信号（供 XHS.MULTI.DISTRICT.V1 使用）

    计算：
    - achievementRate: 达成率 = GREEN 代表 / 总代表
    - redRepCount: RED/BLACK 代表数
    - totalRepCount: 总代表数
    - hospitalDevelopmentCount / targetHospitalCount: 保留扩展
    """
    with db_conn() as conn:
        cur = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN ds.color = 'GREEN' THEN 1 ELSE 0 END) AS green_count,
                SUM(CASE WHEN ds.color IN ('RED','BLACK') THEN 1 ELSE 0 END) AS red_count
            FROM subject s
            LEFT JOIN diagnostic_signal ds
                ON ds.subject_id = s.id AND ds.run_id = ?
            WHERE s.subject_type = 'PERSON'
              AND s.org_id = ?
            """,
            (run_id, district_id),
        )
        row = cur.fetchone() or {"total": 0, "green_count": 0, "red_count": 0}

    total = int(row["total"] or 0)
    green = int(row["green_count"] or 0)
    red = int(row["red_count"] or 0)
    achievement = (green / total) if total > 0 else 0.0

    return {
        "achievementRate": round(achievement, 4),
        "redRepCount": red,
        "totalRepCount": total,
        "hospitalDevelopmentCount": 0,   # 扩展点
        "targetHospitalCount": 1,       # 扩展点（标杆医院目标）
    }


def collect_person_signal(
    person_id: str,
    run_id: str,
) -> dict[str, Any]:
    """反查代表各域灯色（供 XHS.MULTI.PERSON.V1 使用）

    Returns:
        {
            "d1Color", "d2Color", "d4Color", "d5Color": str,
            "redCount", "blackCount": int,
            "isConstraint": bool,
        }
    """
    with db_conn() as conn:
        cur = conn.execute(
            """
            SELECT domain, color FROM diagnostic_signal
            WHERE subject_id = ? AND run_id = ?
              AND domain IN ('D1', 'D2', 'D4', 'D5')
            """,
            (person_id, run_id),
        )
        rows = list(cur.fetchall())

    color_map: dict[str, str] = {}
    for r in rows:
        d = r["domain"] if isinstance(r, dict) else r[0]
        c = r["color"] if isinstance(r, dict) else r[1]
        color_map[d] = c or "GREEN"

    d1 = color_map.get("D1", "GREEN")
    d2 = color_map.get("D2", "GREEN")
    d4 = color_map.get("D4", "GREEN")
    d5 = color_map.get("D5", "GREEN")

    all_colors = [d1, d2, d4, d5]
    red_count = sum(1 for c in all_colors if c == "RED")
    black_count = sum(1 for c in all_colors if c == "BLACK")
    # 约束域：当前示例中 D1 / D5 视为约束域
    is_constraint = d1 in ("RED", "BLACK") or d5 in ("RED", "BLACK")

    return {
        "d1Color": d1,
        "d2Color": d2,
        "d4Color": d4,
        "d5Color": d5,
        "redCount": red_count,
        "blackCount": black_count,
        "isConstraint": is_constraint,
    }


def collect_region_signal(
    region_id: str,
    run_id: str,
) -> dict[str, Any]:
    """反查本区域下辖地区异常信号 + 标杆医院信号（供 XHS.MULTI.REGION.V1 使用）

    Returns:
        {
            "achievementRate": float,         # 达成率 = GREEN 地区 / 总地区
            "redDistrictCount": int,
            "totalDistrictCount": int,
            "benchmarkHospitalSignal": "ABNORMAL"/"NORMAL"/None,
            "abnormalCount": int,             # P1-2 暴露：异常标杆医院数（穿透自 collect_benchmark_signal）
            "totalBenchmarkCount": int,       # P1-2 暴露：下辖标杆医院总数
        }
    """
    with db_conn() as conn:
        cur = conn.execute(
            """
            WITH RECURSIVE region_tree AS (
                SELECT id, org_level FROM organization WHERE id = ?
                UNION ALL
                SELECT o.id, o.org_level FROM organization o
                JOIN region_tree rt ON o.parent_id = rt.id
            )
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN ds.color = 'GREEN' THEN 1 ELSE 0 END) AS green_count,
                SUM(CASE WHEN ds.color IN ('RED','BLACK') THEN 1 ELSE 0 END) AS red_count
            FROM subject s
            LEFT JOIN diagnostic_signal ds
                ON ds.subject_id = s.id AND ds.run_id = ?
            WHERE s.subject_type = 'DISTRICT'
              AND s.org_id IN (SELECT id FROM region_tree WHERE org_level = 'DISTRICT')
            """,
            (region_id, run_id),
        )
        row = cur.fetchone() or {"total": 0, "green_count": 0, "red_count": 0}

    total = int(row["total"] or 0)
    green = int(row["green_count"] or 0)
    red = int(row["red_count"] or 0)
    achievement = (green / total) if total > 0 else 0.0

    # 反查标杆医院信号（P1-2 实体穿透核心）
    benchmark = collect_benchmark_signal(region_id, run_id)

    return {
        "achievementRate": round(achievement, 4),
        "redDistrictCount": red,
        "totalDistrictCount": total,
        "benchmarkHospitalSignal": benchmark["benchmarkHospitalSignal"],
        # P1-2 透出：异常标杆医院数 + 总数，供 REGION 规则引擎引用
        "abnormalCount": benchmark["abnormalCount"],
        "totalBenchmarkCount": benchmark["totalBenchmarkCount"],
    }


def collect_hospital_signal(
    hospital_subject_id: str,
    run_id: str,
) -> dict[str, Any]:
    """反查标杆医院自身信号（供 XHS.MULTI.BENCHMARK_HOSPITAL.V1 使用）

    Returns:
        {
            "isBenchmark": bool,
            "signal": "ABNORMAL"/"NORMAL"/None,
            "monthOverMonthGrowth": float,  # 环比（0=持平，正=增长，负=下降）
            "regionId": str,                # 所属 region（用于 evidence）
        }
    """
    with db_conn() as conn:
        cur = conn.execute(
            """
            SELECT s.hospital_id, s.org_id, h.is_benchmark
            FROM subject s
            JOIN hospital h ON s.hospital_id = h.id
            WHERE s.id = ? AND s.subject_type = 'HOSPITAL'
            """,
            (hospital_subject_id,),
        )
        row = cur.fetchone()
        if not row:
            return {
                "isBenchmark": False,
                "signal": None,
                "monthOverMonthGrowth": 0.0,
                "regionId": None,
            }

        is_benchmark = bool(row["is_benchmark"])
        district_id = row["org_id"]

        # 上溯到 region
        cur2 = conn.execute(
            """
            WITH RECURSIVE up_tree AS (
                SELECT id, parent_id, org_level FROM organization WHERE id = ?
                UNION ALL
                SELECT o.id, o.parent_id, o.org_level FROM organization o
                JOIN up_tree ut ON o.id = ut.parent_id
            )
            SELECT id FROM up_tree WHERE org_level = 'REGION' LIMIT 1
            """,
            (district_id,),
        )
        region_row = cur2.fetchone()
        region_id = region_row["id"] if region_row else None

        # 反查本标杆医院当前 run 的诊断信号
        cur3 = conn.execute(
            """
            SELECT color FROM diagnostic_signal
            WHERE subject_id = ? AND run_id = ?
              AND color IN ('RED', 'BLACK', 'YELLOW')
            LIMIT 1
            """,
            (hospital_subject_id, run_id),
        )
        sig_row = cur3.fetchone()

    signal: Optional[str]
    if not sig_row:
        signal = "NORMAL"
    elif sig_row["color"] in ("RED", "BLACK"):
        signal = "ABNORMAL"
    else:
        signal = "NORMAL"

    # 环比：MVP 简化为常量（实际生产需从 metric_snapshot 取前月对比）
    mom_growth = 0.0

    return {
        "isBenchmark": is_benchmark,
        "signal": signal,
        "monthOverMonthGrowth": mom_growth,
        "regionId": region_id,
    }


# ============================================================
# Signal 持久化（测试用）
# ============================================================

def write_signal(
    subject_id: str,
    run_id: str,
    domain: str,
    color: str,
    conn: Optional[Any] = None,
) -> str:
    """写入诊断信号（用于测试和模拟）

    注意：diagnostic_signal 表无 executed_at 列，只有 created_at/updated_at

    Args:
        subject_id: 诊断对象 ID
        run_id: 运行 ID
        domain: 诊断域（D1/D2/D4/D5 等）
        color: 灯色（RED/BLACK/YELLOW/GREEN）
        conn: 可选外部连接，用于避免 SQLite "database is locked"。
             传 None 时内部自动获取连接。
    """
    signal_id = f"sig_{uuid.uuid4().hex[:12]}"
    now = datetime.now().isoformat()
    sql = """
        INSERT OR IGNORE INTO diagnostic_signal
        (id, run_id, subject_id, domain, level, color, created_at, updated_at)
        VALUES (?, ?, ?, ?, 'L3', ?, ?, ?)
    """
    params = (signal_id, run_id, subject_id, domain, color, now, now)
    if conn is not None:
        # 复用调用方连接，避免 SQLite 锁竞争
        conn.execute(sql, params)
    else:
        with db_conn() as _conn:
            _conn.execute(sql, params)
    return signal_id


__all__ = [
    "collect_benchmark_signal",
    "collect_district_signal",
    "collect_person_signal",
    "collect_region_signal",
    "collect_hospital_signal",
    "write_signal",
]
