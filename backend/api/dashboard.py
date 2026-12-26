"""运营看板 API - 7 大指标 + 趋势 + 项目维度

架构师方案 12.1 第 7 项：运营看板
- GET /dashboard/overview 总览 7 指标（readiness/card_published/delivered/
  feedback_received/closed/overridden/rerun）+ total_cases/sla_breach/active_runs
- GET /dashboard/trends 按 period 聚合 case 数 + 灯色分布
- GET /dashboard/projects/{project_id} 项目维度统计
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from loguru import logger

from models.database import db_conn
from utils.jwt_auth import UserContext, current_user

router = APIRouter()


# ============================================================
# 辅助函数
# ============================================================

def _count(conn, sql: str, params: tuple = ()) -> int:
    """执行 COUNT 查询并返回整数（异常时返回 0）"""
    try:
        cur = conn.execute(sql, params)
        row = cur.fetchone()
        if row is None:
            return 0
        # 兼容 COUNT(*) AS cnt / COUNT(*) 两种返回
        if "cnt" in row.keys():
            return int(row["cnt"] or 0)
        return int(list(row)[0] or 0)
    except Exception as e:
        logger.warning(f"看板计数查询失败: {sql} - {e}")
        return 0


# ============================================================
# 端点
# ============================================================

@router.get("/dashboard/overview", summary="运营看板总览指标")
async def get_dashboard_overview(
    user: UserContext = Depends(current_user),
):
    """运营看板总览：7 大主指标 + 辅助指标

    - readiness: 就绪数量（diagnostic_run.status = 'DATA_READY'）
    - card_published: 出卡数量（diagnostic_case.status = 'PUBLISHED'）
    - delivered: 触达数量（task.status IN ('ASSIGNED','PENDING')）
    - feedback_received: 反馈数量（appeal.status='APPEALED' + task.action='feedback' 且 COMPLETED）
    - closed: 闭环数量（diagnostic_case.status = 'CLOSED'）
    - overridden: 改判数量（appeal.decision = 'OVERTURNED'）
    - rerun: 重跑数量（audit_event.event_type = 'RUN_RETRIED'）
    - total_cases: 案例总数
    - sla_breach_count: SLA 超时数量（workflow_instance.escalated = 1）
    - active_runs: 进行中运行数量（status IN ('RUNNING','PENDING')）
    """
    with db_conn() as conn:
        readiness = _count(
            conn,
            "SELECT COUNT(*) AS cnt FROM diagnostic_run WHERE status = 'DATA_READY'",
        )
        card_published = _count(
            conn,
            "SELECT COUNT(*) AS cnt FROM diagnostic_case WHERE status = 'PUBLISHED'",
        )
        delivered = _count(
            conn,
            "SELECT COUNT(*) AS cnt FROM task WHERE status = 'ASSIGNED' OR status = 'PENDING'",
        )
        feedback_appealed = _count(
            conn,
            "SELECT COUNT(*) AS cnt FROM appeal WHERE status = 'APPEALED'",
        )
        feedback_task = _count(
            conn,
            "SELECT COUNT(*) AS cnt FROM task WHERE action = 'feedback' AND status = 'COMPLETED'",
        )
        feedback_received = feedback_appealed + feedback_task
        closed = _count(
            conn,
            "SELECT COUNT(*) AS cnt FROM diagnostic_case WHERE status = 'CLOSED'",
        )
        overridden = _count(
            conn,
            "SELECT COUNT(*) AS cnt FROM appeal WHERE decision = 'OVERTURNED'",
        )
        rerun = _count(
            conn,
            "SELECT COUNT(*) AS cnt FROM audit_event WHERE event_type = 'RUN_RETRIED'",
        )
        total_cases = _count(
            conn,
            "SELECT COUNT(*) AS cnt FROM diagnostic_case",
        )
        sla_breach_count = _count(
            conn,
            "SELECT COUNT(*) AS cnt FROM workflow_instance WHERE escalated = 1",
        )
        active_runs = _count(
            conn,
            "SELECT COUNT(*) AS cnt FROM diagnostic_run WHERE status IN ('RUNNING', 'PENDING')",
        )

    return {
        "readiness": readiness,
        "card_published": card_published,
        "delivered": delivered,
        "feedback_received": feedback_received,
        "closed": closed,
        "overridden": overridden,
        "rerun": rerun,
        "total_cases": total_cases,
        "sla_breach_count": sla_breach_count,
        "active_runs": active_runs,
    }


@router.get("/dashboard/trends", summary="趋势：按 period 聚合 case 数 + 灯色分布")
async def get_dashboard_trends(
    user: UserContext = Depends(current_user),
):
    """按 period 聚合 case 数与 signal 灯色分布（取最近 12 个 period）

    返回嵌套结构：[{period, case_count, color_distribution: [{color, count}, ...]}]
    前端 DashboardTrend 类型期望此结构。
    """
    sql = """
        SELECT r.period,
               COUNT(DISTINCT c.id) AS case_count,
               s.color,
               COUNT(s.id) AS signal_count
        FROM diagnostic_case c
        JOIN diagnostic_run r ON c.run_id = r.id
        LEFT JOIN diagnostic_signal s ON s.run_id = r.id AND s.subject_id = c.subject_id
        GROUP BY r.period, s.color
        ORDER BY r.period DESC
        LIMIT 48
    """
    with db_conn() as conn:
        try:
            cur = conn.execute(sql)
            rows = [dict(r) for r in cur.fetchall()]
        except Exception as e:
            logger.warning(f"看板趋势查询失败: {e}")
            return []

    # 按 period 聚合成嵌套结构
    period_map: dict[str, dict[str, Any]] = {}
    for r in rows:
        p = r["period"]
        if p not in period_map:
            period_map[p] = {
                "period": p,
                "case_count": int(r["case_count"] or 0),
                "color_distribution": [],
            }
        if r["color"]:
            period_map[p]["color_distribution"].append({
                "color": r["color"],
                "count": int(r["signal_count"] or 0),
            })
    # 按 period 倒序
    return sorted(period_map.values(), key=lambda x: x["period"], reverse=True)[:12]


@router.get("/dashboard/projects/{project_id}", summary="项目维度统计")
async def get_dashboard_project(
    project_id: str,
    user: UserContext = Depends(current_user),
):
    """项目维度统计：run_count / case_count / color_distribution

    通过 project_version 关联 diagnostic_run → diagnostic_case/signal
    """
    with db_conn() as conn:
        run_count = _count(
            conn,
            """
            SELECT COUNT(*) AS cnt FROM diagnostic_run r
            WHERE r.project_version_id IN (
                SELECT id FROM project_version WHERE project_id = ?
            )
            """,
            (project_id,),
        )
        case_count = _count(
            conn,
            """
            SELECT COUNT(*) AS cnt FROM diagnostic_case c
            JOIN diagnostic_run r ON c.run_id = r.id
            WHERE r.project_version_id IN (
                SELECT id FROM project_version WHERE project_id = ?
            )
            """,
            (project_id,),
        )

        color_distribution: dict[str, int] = {"GREEN": 0, "YELLOW": 0, "RED": 0, "BLACK": 0}
        try:
            cur = conn.execute(
                """
                SELECT s.color, COUNT(*) AS cnt
                FROM diagnostic_signal s
                JOIN diagnostic_run r ON s.run_id = r.id
                WHERE r.project_version_id IN (
                    SELECT id FROM project_version WHERE project_id = ?
                )
                GROUP BY s.color
                """,
                (project_id,),
            )
            for row in cur.fetchall():
                color = row["color"]
                if color:
                    color_distribution[color] = color_distribution.get(color, 0) + int(row["cnt"] or 0)
        except Exception as e:
            logger.warning(f"项目灯色分布查询失败: {e}")

    return {
        "project_id": project_id,
        "run_count": run_count,
        "case_count": case_count,
        "color_distribution": color_distribution,
    }


# ============================================================
# M4 双轨准确率统计（v2.0 影子试点）
# ============================================================

_COLOR_PRIORITY = {"BLACK": 4, "RED": 3, "YELLOW": 2, "GREEN": 1}


def _case_system_color_from_signals(signals: list[dict]) -> Any:
    """从 signal 列表取最高优先级灯色"""
    if not signals:
        return None
    sorted_signals = sorted(
        signals,
        key=lambda s: _COLOR_PRIORITY.get(s.get("color") or "", 0),
        reverse=True,
    )
    return sorted_signals[0].get("color")


@router.get("/dashboard/accuracy", summary="M4 双轨准确率统计")
async def get_dashboard_accuracy(
    period: str | None = None,
    project_id: str | None = None,
    user: UserContext = Depends(current_user),
):
    """统计人工 vs 系统灯色一致率

    返回：
    - total_labeled: 已标注 case 数
    - agreement_count: 一致 case 数
    - disagreement_count: 不一致 case 数
    - accuracy: 一致率（0-1）
    - by_color: 按系统灯色分组的准确率
    - disagreement_samples: 不一致 case 列表（前 20 条）
    """
    sql = """
        SELECT dc.id AS case_id, dc.subject_id, dc.run_id, dc.manual_color,
               dc.manual_decided_by, dc.manual_decided_at, dc.manual_note,
               r.period, r.project_version_id
        FROM diagnostic_case dc
        JOIN diagnostic_run r ON dc.run_id = r.id
        WHERE dc.manual_color IS NOT NULL
    """
    params: list[Any] = []
    if period:
        sql += " AND r.period = ?"
        params.append(period)
    if project_id:
        sql += " AND r.project_version_id IN (SELECT id FROM project_version WHERE project_id = ?)"
        params.append(project_id)
    sql += " ORDER BY r.period DESC, dc.id LIMIT 500"

    with db_conn() as conn:
        cur = conn.execute(sql, params)
        cases = [dict(r) for r in cur.fetchall()]

        # 批量取每个 case 的 system_color
        case_system_map: dict[str, str] = {}
        if cases:
            run_subject_pairs = {(c["run_id"], c["subject_id"]) for c in cases}
            for run_id, subject_id in run_subject_pairs:
                cur = conn.execute(
                    """
                    SELECT color FROM diagnostic_signal
                    WHERE run_id = ? AND subject_id = ?
                    ORDER BY CASE color WHEN 'BLACK' THEN 0 WHEN 'RED' THEN 1
                                         WHEN 'YELLOW' THEN 2 ELSE 3 END
                    LIMIT 1
                    """,
                    (run_id, subject_id),
                )
                row = cur.fetchone()
                if row:
                    case_system_map[(run_id, subject_id)] = row["color"]

    # 统计
    total_labeled = len(cases)
    agreement_count = 0
    disagreement_count = 0
    by_color_stats: dict[str, dict[str, int]] = {
        c: {"total": 0, "agreement": 0} for c in ["GREEN", "YELLOW", "RED", "BLACK"]
    }
    disagreement_samples: list[dict[str, Any]] = []

    for c in cases:
        sys_color = case_system_map.get((c["run_id"], c["subject_id"]))
        man_color = c.get("manual_color")
        agree = sys_color == man_color

        if sys_color and sys_color in by_color_stats:
            by_color_stats[sys_color]["total"] += 1
            if agree:
                by_color_stats[sys_color]["agreement"] += 1

        if agree:
            agreement_count += 1
        else:
            disagreement_count += 1
            if len(disagreement_samples) < 20:
                disagreement_samples.append({
                    "case_id": c["case_id"],
                    "subject_id": c["subject_id"],
                    "period": c.get("period"),
                    "system_color": sys_color,
                    "manual_color": man_color,
                    "manual_decided_by": c.get("manual_decided_by"),
                    "manual_note": c.get("manual_note"),
                })

    accuracy = (agreement_count / total_labeled) if total_labeled > 0 else 0.0

    by_color: dict[str, float] = {}
    for color, stats in by_color_stats.items():
        by_color[color] = (stats["agreement"] / stats["total"]) if stats["total"] > 0 else 0.0

    return {
        "total_labeled": total_labeled,
        "agreement_count": agreement_count,
        "disagreement_count": disagreement_count,
        "accuracy": round(accuracy, 4),
        "by_color": by_color,
        "disagreement_samples": disagreement_samples,
    }


# ============================================================
# v3.2 风险传导链（4 层管理穿透）
# 提案 §3.2：rep → district_mgr → region_mgr → management
# ============================================================

# 4 层岗位映射（演示用；如未来需精细化，可改读 position_meta 表）
RISK_LAYER_MAP: dict[str, dict[str, Any]] = {
    "医药代表": {
        "layer": 1, "label_zh": "代表", "label_en": "Representative",
        "color_zh": "代表层",
    },
    "医药代表-YK": {
        "layer": 1, "label_zh": "代表（YK）", "label_en": "Representative (YK)",
        "color_zh": "代表层",
    },
    "地区经理": {
        "layer": 2, "label_zh": "地区经理", "label_en": "District Manager",
        "color_zh": "地区层",
    },
    "区域经理": {
        "layer": 3, "label_zh": "区域经理", "label_en": "Region Manager",
        "color_zh": "区域层",
    },
    "大区经理": {
        "layer": 4, "label_zh": "大区经理", "label_en": "Big Region",
        "color_zh": "大区层",
    },
}


@router.get("/dashboard/risk-propagation", summary="风险传导链（v3.2 · 4 层管理穿透）")
async def get_risk_propagation(
    period: str | None = Query(default=None, description="期间 YYYY-MM；默认本月"),
    user: UserContext = Depends(current_user),
):
    """4 层传导链：代表 → 地区经理 → 区域经理 → 大区经理

    节点信息：
      - layer: 1~4
      - position_code: 岗位 code
      - label_zh: 岗位中文名
      - total_persons: 该岗位在职总人数
      - red_black_count: 本月有 RED/BLACK 信号的主体数
      - red_black_rate: 红灯/黑灯比例
      - max_color: 该岗位本月最高严重度灯色
      - sample_subjects: 信号最多的前 3 个主体（subject_id + name）
    """
    if not period:
        period = datetime.now().strftime("%Y-%m")

    layers_out: list[dict[str, Any]] = []
    summary = {
        "red_reps": 0,
        "affected_districts": 0,
        "affected_regions": 0,
        "max_depth": 4,
        "period": period,
    }

    with db_conn() as conn:
        # ① 各岗位在职总人数
        cur = conn.execute("""
            SELECT position_code, COUNT(*) AS cnt
            FROM position_assignment
            WHERE is_current = 1 AND position_code IN (
                '医药代表', '医药代表-YK', '地区经理', '区域经理', '大区经理'
            )
            GROUP BY position_code
        """)
        total_by_pos: dict[str, int] = {r["position_code"]: r["cnt"] for r in cur.fetchall()}

        # ② 本月红黑灯信号（按 person_id 聚合）
        # signal.subject_id 实际指向 person_id（v2 演示数据结构）
        cur = conn.execute(
            """
            SELECT ds.subject_id AS person_id,
                   pa.position_code,
                   p.name AS person_name,
                   MAX(
                     CASE ds.color
                       WHEN 'BLACK' THEN 4
                       WHEN 'RED' THEN 3
                       WHEN 'YELLOW' THEN 2
                       ELSE 1
                     END
                   ) AS severity
            FROM diagnostic_signal ds
            JOIN position_assignment pa ON pa.person_id = ds.subject_id
                AND pa.is_current = 1
                AND pa.position_code IN (
                  '医药代表', '医药代表-YK', '地区经理', '区域经理', '大区经理'
                )
            LEFT JOIN person p ON p.id = ds.subject_id
            WHERE ds.created_at LIKE ?
            GROUP BY ds.subject_id, pa.position_code, p.name
            HAVING severity >= 3
            """,
            (f"{period}%",),
        )
        affected_rows = cur.fetchall()

        # ③ 按岗位聚合
        by_pos: dict[str, dict[str, Any]] = {}
        for r in affected_rows:
            pos = r["position_code"]
            by_pos.setdefault(pos, {
                "red_black_count": 0, "max_severity": 0,
                "sample_subjects": [],
            })
            by_pos[pos]["red_black_count"] += 1
            by_pos[pos]["max_severity"] = max(
                by_pos[pos]["max_severity"], r["severity"] or 0
            )
            if len(by_pos[pos]["sample_subjects"]) < 3:
                by_pos[pos]["sample_subjects"].append({
                    "person_id": r["person_id"],
                    "person_name": r["person_name"] or r["person_id"],
                })

        # ④ 按 layer 顺序输出
        layer_severity_color = {4: "BLACK", 3: "RED", 2: "YELLOW", 1: "GREEN"}
        for pos, meta in sorted(
            RISK_LAYER_MAP.items(), key=lambda x: x[1]["layer"]
        ):
            total = total_by_pos.get(pos, 0)
            affected = by_pos.get(pos, {})
            count = affected.get("red_black_count", 0)
            rate = round(count / total, 3) if total > 0 else 0.0
            sev = affected.get("max_severity", 0)
            max_color = layer_severity_color.get(sev, "GREEN")
            layers_out.append({
                "layer": meta["layer"],
                "position_code": pos,
                "label_zh": meta["label_zh"],
                "label_en": meta["label_en"],
                "total_persons": total,
                "red_black_count": count,
                "red_black_rate": rate,
                "max_color": max_color,
                "sample_subjects": affected.get("sample_subjects", []),
            })

        # ⑤ summary
        if len(layers_out) >= 1:
            summary["red_reps"] = layers_out[0]["red_black_count"]
        if len(layers_out) >= 2:
            summary["affected_districts"] = layers_out[1]["red_black_count"]
        if len(layers_out) >= 3:
            summary["affected_regions"] = layers_out[2]["red_black_count"]

    return {
        "period": period,
        "generated_at": datetime.now().isoformat(),
        "summary": summary,
        "layers": layers_out,
    }


__all__ = ["router"]
