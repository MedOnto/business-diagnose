"""指标快照服务 - 冻结不可变 + 血缘追溯

架构师方案 ADR-05：诊断快照不可变
- 固化数据/规则/组织/模型版本
- 同快照 + 同规则 = 同结果（可复算可回放）
- 每个指标保留源批次、公式版本、组织快照与时间口径
"""
from __future__ import annotations

import hashlib
import json
import uuid
from contextlib import nullcontext
from datetime import datetime, timezone
from typing import Any, Optional

from loguru import logger

from models.database import db_conn


# ============================================================
# 快照冻结
# ============================================================

def freeze_snapshot(
    *,
    metric_id: str,
    subject_id: str,
    period: str,
    value: float,
    dimensions: dict[str, Any],
    source_batch_ids: list[str],
    formula_version: str,
    org_snapshot_id: str,
    time_grain: str = "MONTH",
    run_id: Optional[str] = None,
    quality_score: Optional[float] = None,
) -> str:
    """冻结指标快照（不可变）

    返回 snapshot_id。同 (metric_id, subject_id, period, source_batch_ids, formula_version)
    视为同一快照，重复冻结返回已有 ID（幂等）。
    """
    source_hash = _hash_source(source_batch_ids, formula_version, dimensions)
    snapshot_id = _gen_snapshot_id(metric_id, subject_id, period, source_hash)

    with db_conn() as conn:
        # 幂等检查
        cur = conn.execute(
            "SELECT id FROM metric_snapshot WHERE id = ?",
            (snapshot_id,),
        )
        existing = cur.fetchone()
        if existing:
            logger.debug(f"快照已存在（幂等）: {snapshot_id}")
            return snapshot_id

        lineage = {
            "dimensions": dimensions, "source_batch_ids": source_batch_ids,
            "source_hash": source_hash, "quality_score": quality_score,
        }
        conn.execute(
            """INSERT INTO metric_snapshot
               (id, metric_id, subject_id, period, value, lineage, source_batch_id,
                formula_version, org_snapshot_id, time_grain, run_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (snapshot_id, metric_id, subject_id, period, float(value), json.dumps(lineage, ensure_ascii=False),
             source_batch_ids[0] if len(source_batch_ids) == 1 else None,
             formula_version, org_snapshot_id, time_grain, run_id),
        )
    logger.info(f"快照已冻结: {snapshot_id} (metric={metric_id}, subject={subject_id}, period={period})")
    return snapshot_id


def get_snapshot(snapshot_id: str) -> Optional[dict[str, Any]]:
    """获取快照详情"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM metric_snapshot WHERE id = ?",
            (snapshot_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        return _row_to_snapshot(dict(row))


def list_snapshots(
    *,
    metric_id: Optional[str] = None,
    subject_id: Optional[str] = None,
    period: Optional[str] = None,
    run_id: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """查询快照列表"""
    sql = "SELECT * FROM metric_snapshot WHERE 1=1"
    params: list[Any] = []
    if metric_id:
        sql += " AND metric_id = ?"
        params.append(metric_id)
    if subject_id:
        sql += " AND subject_id = ?"
        params.append(subject_id)
    if period:
        sql += " AND period = ?"
        params.append(period)
    if run_id:
        sql += " AND run_id = ?"
        params.append(run_id)
    sql += " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    with db_conn() as conn:
        cur = conn.execute(sql, params)
        return [_row_to_snapshot(dict(r)) for r in cur.fetchall()]


# ============================================================
# 血缘追溯
# ============================================================

def get_lineage(snapshot_id: str) -> dict[str, Any]:
    """获取快照完整血缘

    返回结构：
    {
        "snapshot": {...},
        "metric": {...},
        "sourceBatches": [...],
        "formulaVersion": "...",
        "orgSnapshot": {...},
        "run": {...},
    }
    """
    snap = get_snapshot(snapshot_id)
    if not snap:
        return {"error": "snapshot not found", "snapshotId": snapshot_id}

    lineage: dict[str, Any] = {"snapshot": snap}

    # 指标定义
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM metric_definition WHERE id = ?",
            (snap["metric_id"],),
        )
        m = cur.fetchone()
        if m:
            lineage["metric"] = dict(m)

        # 源批次
        batch_ids = snap.get("source_batch_ids", [])
        if batch_ids:
            placeholders = ",".join("?" * len(batch_ids))
            cur = conn.execute(
                f"SELECT * FROM ingestion_batch WHERE id IN ({placeholders})",
                batch_ids,
            )
            lineage["sourceBatches"] = [dict(r) for r in cur.fetchall()]

        # 组织快照
        if snap.get("org_snapshot_id"):
            cur = conn.execute(
                "SELECT * FROM organization_snapshot WHERE id = ?",
                (snap["org_snapshot_id"],),
            )
            o = cur.fetchone()
            if o:
                lineage["orgSnapshot"] = dict(o)

        # 诊断运行
        if snap.get("run_id"):
            cur = conn.execute(
                "SELECT id, project_version_id, period, status FROM diagnostic_run WHERE id = ?",
                (snap["run_id"],),
            )
            r = cur.fetchone()
            if r:
                lineage["run"] = dict(r)

    return lineage


def verify_reproducibility(snapshot_id: str) -> dict[str, Any]:
    """验证可复算性：同输入是否产生同结果

    通过比对 source_hash 来判定。
    """
    snap = get_snapshot(snapshot_id)
    if not snap:
        return {"error": "snapshot not found"}

    recomputed_hash = _hash_source(
        snap.get("source_batch_ids", []),
        snap.get("formula_version", ""),
        snap.get("dimensions", {}),
    )
    return {
        "snapshotId": snapshot_id,
        "originalHash": snap.get("source_hash"),
        "recomputedHash": recomputed_hash,
        "reproducible": recomputed_hash == snap.get("source_hash"),
    }


# ============================================================
# 组织快照
# ============================================================

def create_org_snapshot(period: str, description: str = "", *, subjects=None, connection=None) -> str:
    snapshot_id = f"orgsnap_{period}_{uuid.uuid4().hex[:8]}"
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with (db_conn() if connection is None else nullcontext(connection)) as conn:
        organizations = conn.execute(
            "SELECT id, org_code, org_level, parent_id FROM organization ORDER BY id"
        ).fetchall()
        tree = {"period": period, "description": description, "organizations": organizations}
        if subjects is not None:
            tree["subjects"] = subjects
        conn.execute(
            """INSERT INTO organization_snapshot (id, tree_version, effective_at, frozen_tree_json)
               VALUES (?, ?, ?, ?)""",
            (snapshot_id, period, now.isoformat(sep=" "), json.dumps(tree, ensure_ascii=False)),
        )
    return snapshot_id


def get_org_snapshot(snapshot_id: str) -> Optional[dict[str, Any]]:
    """获取组织快照"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM organization_snapshot WHERE id = ?",
            (snapshot_id,),
        )
        row = cur.fetchone()
        return dict(row) if row else None


# ============================================================
# 内部工具
# ============================================================

def _hash_source(batch_ids: list[str], formula_version: str, dimensions: dict[str, Any]) -> str:
    raw = json.dumps({
        "batches": sorted(batch_ids),
        "formula": formula_version,
        "dims": dimensions,
    }, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _gen_snapshot_id(metric_id: str, subject_id: str, period: str, source_hash: str) -> str:
    raw = f"{metric_id}|{subject_id}|{period}|{source_hash[:16]}"
    h = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
    return f"ms_{h}"


def _row_to_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    lineage = json.loads(row.get("lineage") or "{}")
    for key in ("dimensions", "source_batch_ids", "source_hash", "quality_score"):
        if key in lineage:
            row[key] = lineage[key]
        elif isinstance(row.get(key), str) and key in ("dimensions", "source_batch_ids"):
            row[key] = json.loads(row[key])
    if "source_batch_ids" not in row and row.get("source_batch_id"):
        row["source_batch_ids"] = [row["source_batch_id"]]
    row.setdefault("frozen_at", row.get("created_at"))
    return row
