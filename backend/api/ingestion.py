"""数据接入 API - 批次登记 + 质量校验

架构师方案 11.2：数据批次登记 + 质量校验门禁
- 登记采集批次（contract_id / period / checksum / row_count）
- 执行质量校验，输出 score / issue_count / decision（PASS/WARN/FAIL）
- 门禁失败 → 发布 DataQualityGateFailed；通过 → 发布 DataQualityGatePassed
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from loguru import logger

from models.database import db_conn
from models.schemas import IngestionBatchCreate
from services.audit_service import AuditEventType, log_audit
from services.event_bus import EventType, publish_event
from services.iam import Permission, require_permission
from utils.jwt_auth import UserContext, current_user

router = APIRouter()


# ============================================================
# 端点
# ============================================================

@router.get("/ingestion-batches", summary="查询数据批次列表")
async def list_ingestion_batches(
    contract_id: Optional[str] = None,
    period: Optional[str] = None,
    status_filter: Optional[str] = None,
    page: int = 1,
    size: int = 50,
    user: UserContext = Depends(current_user),
):
    """查询采集批次列表，支持 contract_id / period / status 过滤 + 分页"""
    sql = "SELECT * FROM ingestion_batch WHERE 1=1"
    params: list = []
    if contract_id:
        sql += " AND contract_id = ?"
        params.append(contract_id)
    if period:
        sql += " AND period = ?"
        params.append(period)
    if status_filter:
        sql += " AND status = ?"
        params.append(status_filter)
    sql += " ORDER BY ingested_at DESC"
    with db_conn() as conn:
        cur = conn.execute(sql, params)
        all_rows = [dict(r) for r in cur.fetchall()]
    size = max(1, min(size, 200))
    page = max(1, page)
    start = (page - 1) * size
    paged = all_rows[start:start + size]
    return {"items": paged, "total": len(all_rows), "page": page, "size": size}


@router.post("/ingestion-batches", status_code=201, summary="登记数据批次")
async def create_ingestion_batch(
    req: IngestionBatchCreate,
    user: UserContext = Depends(current_user),
):
    """登记一个采集批次（状态初始化为 RECEIVED）"""
    batch_id = f"ib_{uuid.uuid4().hex[:12]}"
    ingested_at = datetime.now().isoformat()
    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO ingestion_batch
            (id, contract_id, period, checksum, row_count, status, ingested_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                batch_id, req.contract_id, req.period, req.checksum,
                req.row_count, "RECEIVED", ingested_at,
            ),
        )
        cur = conn.execute("SELECT * FROM ingestion_batch WHERE id = ?", (batch_id,))
        row = dict(cur.fetchone())

    # 发布事件
    try:
        publish_event(
            "DataBatchIngested",
            producer="ingestion_api",
            summary={
                "batch_id": batch_id,
                "contract_id": req.contract_id,
                "period": req.period,
            },
        )
    except Exception as e:
        logger.warning(f"发布 DataBatchIngested 事件失败: {e}")

    # 写审计
    try:
        log_audit(
            event_type=AuditEventType.DATA_INGESTED,
            actor=user.user_id,
            action="ingest",
            target_type="ingestion_batch",
            target_id=batch_id,
        )
    except Exception as e:
        logger.warning(f"写审计失败: {e}")

    return row


@router.post("/ingestion-batches/{batch_id}:validate", summary="执行数据质量校验")
async def validate_ingestion_batch(
    batch_id: str,
    user: UserContext = Depends(require_permission(Permission.RUN_START)),
):
    """对指定批次执行质量校验（MVP 简化算法）

    - score = min(1.0, row_count / 1000)
    - issue_count = 0 if row_count > 0 else 1
    - decision: PASS(>=0.95) / WARN(>=0.6) / FAIL(<0.6)
    - PASS/WARN → 批次状态置为 VALIDATED；FAIL → BLOCKED
    """
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM ingestion_batch WHERE id = ?", (batch_id,))
        batch = cur.fetchone()
        if not batch:
            raise HTTPException(status_code=404, detail="数据批次不存在")

        row_count = batch["row_count"] or 0
        score = min(1.0, row_count / 1000) if row_count else 0.0
        issue_count = 0 if row_count > 0 else 1
        if score >= 0.95:
            decision = "PASS"
        elif score >= 0.6:
            decision = "WARN"
        else:
            decision = "FAIL"

        result_id = f"dqr_{uuid.uuid4().hex[:12]}"
        checked_at = datetime.now().isoformat()
        details = json.dumps({"completeness": score}, ensure_ascii=False)
        conn.execute(
            """
            INSERT INTO data_quality_result
            (id, batch_id, score, issue_count, decision, details, checked_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (result_id, batch_id, score, issue_count, decision, details, checked_at),
        )

        # 更新批次状态
        new_status = "BLOCKED" if decision == "FAIL" else "VALIDATED"
        conn.execute(
            "UPDATE ingestion_batch SET status = ? WHERE id = ?",
            (new_status, batch_id),
        )

    # 发布事件
    try:
        if decision == "FAIL":
            publish_event(
                "DataQualityGateFailed",
                producer="ingestion_api",
                summary={
                    "batch_id": batch_id,
                    "score": score,
                    "decision": decision,
                },
            )
        else:
            publish_event(
                "DataQualityGatePassed",
                producer="ingestion_api",
                summary={
                    "batch_id": batch_id,
                    "score": score,
                    "decision": decision,
                },
            )
    except Exception as e:
        logger.warning(f"发布质量门禁事件失败: {e}")

    return {
        "batch_id": batch_id,
        "score": score,
        "issue_count": issue_count,
        "decision": decision,
        # details 与 DB 列、前端类型保持一致，必须是 JSON 字符串（不可为对象，否则前端 <pre> 渲染崩溃）
        "details": details,
    }


@router.get("/data-quality/overview", summary="数据质量总览（DataQualityPage 3 Tab）")
async def get_data_quality_overview(
    period: Optional[str] = None,
    user: UserContext = Depends(current_user),
):
    """数据质量 3 Tab 总览（A.4 实质化）

    ① 完整度 - 本月所有采集批次 + 质量分（avg/PASS/WARN/FAIL）
    ② 异常 - data_quality_result.issue_count > 0 的批次
    ③ 补数工单 - 状态为 BLOCKED 的批次（需补数）

    架构师 §6.5：
    - 完整度 <60% 数据断点 / 不判灯
    - ≥60% 可扫描
    - 门禁：PASS(>=0.95) / WARN(>=0.6) / FAIL(<0.6)
    """
    target_period = period or datetime.now().strftime("%Y-%m")

    with db_conn() as conn:
        # ① 完整度：所有 batch + 关联 quality score
        cur = conn.execute(
            """
            SELECT
                ib.id, ib.contract_id, ib.period, ib.checksum, ib.row_count,
                ib.status AS batch_status, ib.ingested_at,
                dc.source, dc.sla AS contract_sla,
                dqr.score, dqr.decision, dqr.checked_at
            FROM ingestion_batch ib
            LEFT JOIN data_contract dc ON dc.id = ib.contract_id
            LEFT JOIN data_quality_result dqr ON dqr.batch_id = ib.id
            WHERE ib.period = ?
            ORDER BY ib.ingested_at DESC
            """,
            (target_period,),
        )
        batches = [dict(r) for r in cur.fetchall()]

        # 聚合统计
        total = len(batches)
        validated = sum(1 for b in batches if b.get("batch_status") == "VALIDATED")
        blocked = sum(1 for b in batches if b.get("batch_status") == "BLOCKED")
        pass_count = sum(1 for b in batches if b.get("decision") == "PASS")
        warn_count = sum(1 for b in batches if b.get("decision") == "WARN")
        fail_count = sum(1 for b in batches if b.get("decision") == "FAIL")
        avg_score = (
            sum(b.get("score") or 0 for b in batches) / total
            if total > 0
            else 0
        )

    return {
        "period": target_period,
        "summary": {
            "total_batches": total,
            "validated": validated,
            "blocked": blocked,
            "pass": pass_count,
            "warn": warn_count,
            "fail": fail_count,
            "avg_score": round(avg_score, 3),
        },
        "batches": batches,
        "issues": [b for b in batches if (b.get("score") or 0) < 0.95],
        "replenishments": [b for b in batches if b.get("batch_status") == "BLOCKED"],
    }


__all__ = ["router"]
