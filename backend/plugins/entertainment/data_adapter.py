"""招待费数据适配器 - 从 reimbursement_stub 迁移

通过 BaseDataAdapter 接口统一访问招待费数据。
底层仍调用 reimbursement_stub 的 Mock 函数。
"""
from __future__ import annotations

from typing import Any, Optional

from loguru import logger

from plugins.base import BaseDataAdapter


# 招待费必需字段
_REQUIRED_FIELDS = [
    "X1",           # 流向金额完成率
    "C1",           # 招待费率
    "fee_amount",   # 月均招待费金额（元）
    "flow_amount",  # 流向金额（万元）
]

# 指标描述
_METRIC_DESCRIPTIONS = {
    "X1": "流向金额完成率 = 实际流向 / M2目标",
    "C1": "招待费率 = 月均招待费 / 实际流向金额",
    "fee_amount": "月均招待费金额（元）",
    "flow_amount": "1-n月累计实际流向金额（万元）",
    "Y1": "区域/分线平均流向金额完成率",
    "A1": "区域/分线招待费率",
    "feiline": "分线归属（心脑线/消化线）",
    "growth_rate": "流向增长率",
    "monthly_fee_rank": "月均金额排名分位 (0~1)",
}


class EntertainmentDataAdapter(BaseDataAdapter):
    """招待费数据适配器

    封装 reimbursement_stub 的数据获取函数，
    通过统一的 fetch_metrics 接口提供数据。
    """
    adapter_type = "ENTERTAINMENT"
    adapter_name = "招待费数据适配器"

    def get_supported_layers(self) -> list[str]:
        return ["REP", "DISTRICT"]

    def get_required_fields(self) -> list[str]:
        return _REQUIRED_FIELDS

    def get_metric_descriptions(self) -> dict[str, str]:
        return _METRIC_DESCRIPTIONS

    def fetch_metrics(self, period: str, subject_ids: list[str], layer: str) -> list[dict[str, Any]]:
        """获取招待费诊断对象的原始指标数据

        Args:
            period: 诊断周期（如 "2026-07"）
            subject_ids: 诊断对象ID列表
            layer: 层级（"REP" 或 "DISTRICT"）

        Returns:
            指标数据列表
        """
        from data.contracts import reimbursement_stub as stub

        if layer == "DISTRICT":
            return self._fetch_district_metrics(period, subject_ids, stub)
        else:
            return self._fetch_rep_metrics(period, subject_ids, stub)

    def validate_metrics(self, metrics: dict[str, Any]) -> list[str]:
        """校验招待费指标数据完整性"""
        missing = []
        for field in _REQUIRED_FIELDS:
            if field not in metrics or metrics[field] is None:
                missing.append(field)
        return missing

    # ============================================================
    # 代表层数据获取
    # ============================================================

    def _fetch_rep_metrics(self, period: str, subject_ids: list[str], stub: Any) -> list[dict[str, Any]]:
        """获取代表层指标数据"""
        # 获取流向数据
        flow_data = {d["subject_id"]: d for d in stub.fetch_flow_amount(period, subject_ids, layer="REP")}
        # 获取招待费汇总
        summary_data = {d["subject_id"]: d for d in stub.fetch_entertainment_summary(period, subject_ids)}

        results = []
        for sid in subject_ids:
            flow = flow_data.get(sid, {})
            summary = summary_data.get(sid, {})

            metrics = {
                "subject_id": sid,
                "period": period,
                "X1": flow.get("X1", 0.0),
                "flow_amount": flow.get("flow_amount", 0.0),
                "m2_target": flow.get("m2_target", 0.0),
                "fee_amount": summary.get("fee_amount", 0.0),
                "C1": summary.get("C1", 0.0),
                "excluded": summary.get("excluded", False),
            }
            results.append(metrics)

        logger.debug(f"[ENTERTAINMENT] 获取代表层数据: {len(results)} 人")
        return results

    # ============================================================
    # 地区层数据获取
    # ============================================================

    def _fetch_district_metrics(self, period: str, region_ids: list[str], stub: Any) -> list[dict[str, Any]]:
        """获取地区层指标数据"""
        district_data = stub.fetch_district_summary(period, region_ids)
        line_map = {m["region_id"]: m["feiline"] for m in stub.fetch_region_line_mapping(region_ids)}

        results = []
        for d in district_data:
            rid = d["region_id"]
            metrics = {
                "subject_id": rid,
                "subject_name": d.get("region_name", f"地区{rid[-3:]}"),
                "period": period,
                "X1": d.get("C1", 0.0),  # 地区层 X1 用 C1 近似
                "flow_amount": d.get("flow_amount", 0.0),
                "fee_amount": d.get("fee_amount", 0.0),
                "C1": d.get("C1", 0.0),
                "feiline": line_map.get(rid, "心脑线"),
                "rep_count": d.get("rep_count", 0),
            }
            results.append(metrics)

        logger.debug(f"[ENTERTAINMENT] 获取地区层数据: {len(results)} 个地区")
        return results
