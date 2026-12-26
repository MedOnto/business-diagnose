"""一人一院 / 岗位特异化跟踪 API

架构师 §5 沉淀形式：最好是特异化——一人一院
业务侧需求 §5.3：纵向 + 横向；按岗位 / 一人一院

核心业务：
- 纵向跟踪：单个 person 在多个 period 的诊断 / 申诉 / 改进
- 横向合并：按岗位 / 业务线聚合横向对比（同行在做什么）
- 经验蒸馏：把多个 case 的 plan 蒸馏为岗位特异化要点
- 组织复用前脱敏、聚合并人工审核（架构师 9.2）
"""
from __future__ import annotations

import json
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from loguru import logger

from models.database import db_conn
from services.iam import Permission, has_permission
from utils.jwt_auth import UserContext, current_user

router = APIRouter()


# ============================================================
# 辅助函数
# ============================================================

def _parse_json_field(raw: Any) -> Any:
    """安全解析 JSON 字段"""
    if raw is None:
        return None
    if isinstance(raw, (list, dict)):
        return raw
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except Exception:
            return None
    return None


def _color_priority(color: Optional[str]) -> int:
    """灯色优先级（数字越大越严重）"""
    return {"BLACK": 4, "RED": 3, "YELLOW": 2, "GREEN": 1}.get(color or "", 0)


def _max_color(colors: list[Optional[str]]) -> Optional[str]:
    """从一组灯色中取最严重的"""
    valid = [c for c in colors if c]
    if not valid:
        return None
    return sorted(valid, key=_color_priority, reverse=True)[0]


# ============================================================
# 端点
# ============================================================

@router.get("/person-journey/list", summary="一人一院 - 人员清单（按岗位聚合）")
async def list_person_journey(
    position_code: str | None = Query(default=None),
    business_line: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    user: UserContext = Depends(current_user),
):
    """列出有诊断 / 申诉 / 改进数据的人员（一人一院清单）

    业务逻辑：
    - 按 person 聚合：诊断卡数 / 申诉数 / 改进计划数 / 最近活跃期
    - 支持按岗位 / 业务线 / 关键字过滤
    - 权限：本人看自己；管理链看下属；admin/management 看全部
    """
    offset = (page - 1) * size
    perms = set(user.permissions) | set(user.roles)

    where_clauses = ["p.status = 'ACTIVE'"]
    params: list[Any] = []

    if position_code:
        where_clauses.append("p.position_type = ?")
        params.append(position_code)
    if business_line:
        where_clauses.append("p.business_line = ?")
        params.append(business_line)
    if keyword:
        where_clauses.append("(p.name LIKE ? OR p.person_code LIKE ?)")
        like = f"%{keyword}%"
        params.extend([like, like])

    # 权限过滤：仅返回与当前用户相关的 person
    # 本人：person.id = user.person_id
    # 管理链：当前用户是该 person 的上级（org.parent_id = user.org_id）—— 简化为
    #        当 person.org_id 的 parent 是 user.org_id，或 person.org_id = user.org_id
    # 管理员 / 经营管理部：看全部
    is_admin_or_mgmt = (
        "admin" in perms
        or "management" in perms
        or Permission.CASE_READ_ALL in perms
    )
    if not is_admin_or_mgmt:
        # 仅返回与当前用户相关的人员：
        # 1) 本人
        # 2) 同 org 下的下属（即 user 是 manager 时，user.org_id = person.org_id）
        where_clauses.append(
            "(p.id = ? OR p.id IN ("
            "SELECT pa2.person_id FROM position_assignment pa2 "
            "JOIN organization o ON o.id = pa2.org_id "
            "WHERE o.id = ? OR o.parent_id = ?"
            "))"
        )
        params.extend([user.person_id or "", user.org_id or "", user.org_id or ""])

    where_sql = " AND ".join(where_clauses)

    with db_conn() as conn:
        cur = conn.execute(
            f"""
            SELECT
                p.id, p.person_code, p.name, p.position_type, p.business_line,
                p.status, p.joined_at,
                COUNT(DISTINCT dc.id) AS case_count,
                COUNT(DISTINCT a.id) AS appeal_count,
                COUNT(DISTINCT ip.id) AS plan_count,
                MAX(dr.period) AS latest_period
            FROM person p
            LEFT JOIN diagnostic_case dc ON dc.subject_id = p.id
            LEFT JOIN diagnostic_run dr ON dr.id = dc.run_id
            LEFT JOIN appeal a ON a.case_id = dc.id
            LEFT JOIN improvement_plan ip ON ip.case_id = dc.id
            WHERE {where_sql}
            GROUP BY p.id
            ORDER BY latest_period DESC NULLS LAST, p.person_code
            LIMIT ? OFFSET ?
            """,
            params + [size, offset],
        )
        rows = [dict(r) for r in cur.fetchall()]

        cur = conn.execute(
            f"SELECT COUNT(DISTINCT p.id) AS c FROM person p WHERE {where_sql}",
            params,
        )
        total = cur.fetchone()["c"]

        # 补充：按岗位 / 业务线聚合统计（横向对比用）
        cur = conn.execute(
            """
            SELECT position_type, COUNT(*) AS person_count
            FROM person
            WHERE status = 'ACTIVE' AND position_type IS NOT NULL
            GROUP BY position_type
            ORDER BY person_count DESC
            """
        )
        position_breakdown = [dict(r) for r in cur.fetchall()]

    return {
        "items": rows,
        "total": total,
        "page": page,
        "size": size,
        "position_breakdown": position_breakdown,
    }


@router.get("/person-journey/journey/{person_id}", summary="一人一院 - 个人纵向时间线")
async def get_person_journey(
    person_id: str,
    user: UserContext = Depends(current_user),
):
    """单个 person 的纵向时间线（按 period 聚合）

    业务：
    - 纵向：每个月的诊断 / 申诉 / 改进记录
    - 横向：同岗位同业务线其他人员的同期对比（"同行在做什么"）
    - 蒸馏：从多条记录中提取岗位特异化要点
    - 权限：仅本人 / 管理链 / admin 可见
    """
    perms = set(user.permissions) | set(user.roles)
    is_admin_or_mgmt = (
        "admin" in perms
        or "management" in perms
        or Permission.CASE_READ_ALL in perms
    )
    is_self = (user.person_id == person_id)

    with db_conn() as conn:
        # 1) person 主数据
        cur = conn.execute("SELECT * FROM person WHERE id = ?", (person_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="人员不存在")
        person = dict(row)

        # 权限校验：非 admin / 非本人时，校验管理链
        if not (is_admin_or_mgmt or is_self):
            # 是否同 org 或子 org（简化）
            cur2 = conn.execute(
                """
                SELECT 1 FROM person p
                JOIN organization o ON o.id = p.org_id
                WHERE p.id = ?
                  AND (o.id = ? OR o.parent_id = ?)
                """,
                (person_id, user.org_id or "", user.org_id or ""),
            )
            if not cur2.fetchone():
                raise HTTPException(status_code=403, detail="无权查看此人员时间线")

        # 2) 诊断卡时间线（按 period 分组）
        cur = conn.execute(
            """
            SELECT
                dr.period,
                dc.id AS case_id,
                dc.subject_id,
                dc.status AS case_status,
                dc.manual_color,
                (SELECT color FROM diagnostic_signal ds
                 WHERE ds.run_id = dc.run_id AND ds.subject_id = dc.subject_id
                 ORDER BY CASE ds.color WHEN 'BLACK' THEN 0 WHEN 'RED' THEN 1
                                        WHEN 'YELLOW' THEN 2 ELSE 3 END
                 LIMIT 1) AS system_color
            FROM diagnostic_case dc
            JOIN diagnostic_run dr ON dr.id = dc.run_id
            WHERE dc.subject_id = ?
            ORDER BY dr.period DESC
            """,
            (person_id,),
        )
        case_rows = [dict(r) for r in cur.fetchall()]

        # 3) 申诉
        cur = conn.execute(
            """
            SELECT a.*, dr.period
            FROM appeal a
            JOIN diagnostic_case dc ON dc.id = a.case_id
            JOIN diagnostic_run dr ON dr.id = dc.run_id
            WHERE dc.subject_id = ?
            ORDER BY a.created_at DESC
            """,
            (person_id,),
        )
        appeals = [dict(r) for r in cur.fetchall()]
        for a in appeals:
            a["evidence"] = _parse_json_field(a.get("evidence"))

        # 4) 改进计划
        cur = conn.execute(
            """
            SELECT ip.*, dr.period
            FROM improvement_plan ip
            JOIN diagnostic_case dc ON dc.id = ip.case_id
            JOIN diagnostic_run dr ON dr.id = dc.run_id
            WHERE dc.subject_id = ?
            ORDER BY ip.created_at DESC
            """,
            (person_id,),
        )
        plans = [dict(r) for r in cur.fetchall()]
        for p in plans:
            p["smart_items"] = _parse_json_field(p.get("smart_items"))

        # 5) 按 period 聚合（纵向时间线）
        timeline_map: dict[str, dict[str, Any]] = {}
        for c in case_rows:
            period = c.get("period") or "unknown"
            node = timeline_map.setdefault(period, {
                "period": period,
                "case_count": 0,
                "max_color": None,
                "appealed": 0,
                "plan_count": 0,
                "cases": [],
            })
            node["case_count"] += 1
            node["max_color"] = _max_color([node["max_color"], c.get("system_color"), c.get("manual_color")])
            node["cases"].append({
                "case_id": c.get("case_id"),
                "status": c.get("case_status"),
                "system_color": c.get("system_color"),
                "manual_color": c.get("manual_color"),
            })

        for a in appeals:
            period = a.get("period") or "unknown"
            node = timeline_map.setdefault(period, {
                "period": period,
                "case_count": 0,
                "max_color": None,
                "appealed": 0,
                "plan_count": 0,
                "cases": [],
            })
            if a.get("status") in ("APPEALED", "APPROVED", "REJECTED", "PARTIAL"):
                node["appealed"] += 1

        for p in plans:
            period = p.get("period") or "unknown"
            node = timeline_map.setdefault(period, {
                "period": period,
                "case_count": 0,
                "max_color": None,
                "appealed": 0,
                "plan_count": 0,
                "cases": [],
            })
            node["plan_count"] += 1

        timeline = sorted(timeline_map.values(), key=lambda x: x["period"], reverse=True)

        # 7) 横向对比：同岗位同业务线其他人员的同期活跃度
        cur = conn.execute(
            """
            SELECT
                p.id, p.person_code, p.name,
                COUNT(DISTINCT dc.id) AS case_count,
                COUNT(DISTINCT ip.id) AS plan_count,
                MAX(dr.period) AS latest_period
            FROM person p
            LEFT JOIN diagnostic_case dc ON dc.subject_id = p.id
            LEFT JOIN diagnostic_run dr ON dr.id = dc.run_id
            LEFT JOIN improvement_plan ip ON ip.case_id = dc.id
            WHERE p.position_type = ?
              AND p.business_line = ?
              AND p.id != ?
              AND p.status = 'ACTIVE'
            GROUP BY p.id
            ORDER BY case_count DESC
            LIMIT 10
            """,
            (person.get("position_type"), person.get("business_line"), person_id),
        )
        peers = [dict(r) for r in cur.fetchall()]

    # 8) 蒸馏结果：把多个 plan / knowledge 汇总为岗位特异化要点
    distillation = {
        "key_actions": [],
        "frequent_appeals": [],
        "frequent_colors": [],
    }
    for p in plans:
        items = p.get("smart_items") or []
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict) and it.get("value"):
                    distillation["key_actions"].append(it["value"])
    distillation["key_actions"] = list(dict.fromkeys(distillation["key_actions"]))[:5]

    appeal_status_count: dict[str, int] = {}
    for a in appeals:
        s = a.get("status") or "UNKNOWN"
        appeal_status_count[s] = appeal_status_count.get(s, 0) + 1
    distillation["frequent_appeals"] = [
        {"status": k, "count": v} for k, v in appeal_status_count.items()
    ]

    color_count: dict[str, int] = {}
    for c in case_rows:
        col = c.get("manual_color") or c.get("system_color") or "UNKNOWN"
        color_count[col] = color_count.get(col, 0) + 1
    distillation["frequent_colors"] = [
        {"color": k, "count": v} for k, v in color_count.items()
    ]

    # 9) 汇总指标
    summary = {
        "total_periods": len(timeline),
        "total_cases": len(case_rows),
        "total_appeals": len(appeals),
        "total_plans": len(plans),
        "approved_appeals": sum(1 for a in appeals if a.get("decision") == "APPROVED"),
        "rejected_appeals": sum(1 for a in appeals if a.get("decision") == "REJECTED"),
    }

    return {
        "person": person,
        "summary": summary,
        "timeline": timeline,
        "appeals": appeals,
        "plans": plans,
        "peers": peers,
        "distillation": distillation,
    }


@router.get("/person-journey/position-matrix", summary="一人一院 - 岗位矩阵（横向对比）")
async def get_position_matrix(
    business_line: str | None = Query(default=None),
    user: UserContext = Depends(current_user),
):
    """岗位矩阵：按岗位 + 业务线聚合横向对比

    业务：
    - 每行 = 1 个岗位类型
    - 列 = 人员数 / 总诊断卡 / 申诉率 / 计划完成率 / 平均灯色
    """
    where_clauses = ["p.status = 'ACTIVE'"]
    params: list[Any] = []
    if business_line:
        where_clauses.append("p.business_line = ?")
        params.append(business_line)
    where_sql = " AND ".join(where_clauses)

    with db_conn() as conn:
        cur = conn.execute(
            f"""
            SELECT
                COALESCE(p.position_type, 'UNASSIGNED') AS position_type,
                COALESCE(p.business_line, 'GENERAL') AS business_line,
                COUNT(DISTINCT p.id) AS person_count,
                COUNT(DISTINCT dc.id) AS case_count,
                COUNT(DISTINCT a.id) AS appeal_count,
                COUNT(DISTINCT ip.id) AS plan_count,
                COUNT(DISTINCT CASE WHEN ip.status IN ('APPROVED','CLOSED') THEN ip.id END) AS plan_done
            FROM person p
            LEFT JOIN diagnostic_case dc ON dc.subject_id = p.id
            LEFT JOIN appeal a ON a.case_id = dc.id
            LEFT JOIN improvement_plan ip ON ip.case_id = dc.id
            WHERE {where_sql}
            GROUP BY p.position_type, p.business_line
            ORDER BY case_count DESC
            """,
            params,
        )
        rows = [dict(r) for r in cur.fetchall()]

    # 计算聚合指标
    for r in rows:
        cc = r.get("case_count") or 0
        ac = r.get("appeal_count") or 0
        pc = r.get("plan_count") or 0
        pd = r.get("plan_done") or 0
        r["appeal_rate"] = round(ac / cc, 3) if cc > 0 else 0
        r["plan_done_rate"] = round(pd / pc, 3) if pc > 0 else 0

    return {
        "rows": rows,
        "total": len(rows),
        "business_line": business_line,
    }

__all__ = ["router"]
