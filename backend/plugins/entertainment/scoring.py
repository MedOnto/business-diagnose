"""招待费评分插件 - V2.0/V2.1 两维评分体系

从 services/scoring_service.py 迁移而来，实现：
- 业绩达标评分（55分，6档阶梯制）
- 费用效率评分（45分 = 费率32分8档动态百分位 + 月均金额13分4档排名）
- 两维交叉预警判定（仅输出🔴风险 + ⚠️关注两类）
- 派生指标计算（fee_ratio / income_ratio）
- 支持代表层和地区层两种对比基准
- 连续月份追踪状态

参考文档：
- 招待费快速扫描预警PDCA闭环体系（地区+代表层级）20260724
- 指标取数清单V2.1
"""
from __future__ import annotations

import statistics
from typing import Any, Optional

from loguru import logger

from plugins.base import BaseScoringPlugin, BaseOutputSchema, SubjectMetrics, ScoringResult


# ============================================================
# 业绩达标评分（55分，6档阶梯制）
# ============================================================

# 6档阶梯：ratio = X1 / benchmark → score
_PERF_TIERS = [
    # (threshold_ratio, score, label, tier_number)
    (1.0,  55, "优秀",     1),
    (0.8,  47, "接近达标", 2),
    (0.6,  37, "进度良好", 3),
    (0.45, 27, "一般",     4),
    (0.30, 16, "偏慢",     5),
    (0.0,   7, "严重滞后", 6),
]


def _calc_performance_score(X1: float, benchmark: float) -> tuple[int, str, int]:
    """业绩达标评分（6档阶梯制）"""
    if benchmark <= 0:
        return (55, "优秀", 1) if X1 >= 0 else (7, "严重滞后", 6)

    ratio = X1 / benchmark
    for threshold, score, label, tier in _PERF_TIERS:
        if ratio >= threshold:
            return score, label, tier
    return 7, "严重滞后", 6


# ============================================================
# 费用效率评分（45分 = 32 + 13）
# ============================================================

_FEE_PERCENTILE_TIERS = [
    (0.125, 32, 1),
    (0.25,  28, 2),
    (0.375, 24, 3),
    (0.50,  20, 4),
    (0.625, 16, 5),
    (0.75,  12, 6),
    (0.875,  8, 7),
    (1.01,   4, 8),
]

_AMOUNT_RANK_TIERS = [
    (0.25, 13, 1),
    (0.50, 10, 2),
    (0.75,  6, 3),
    (1.01,  3, 4),
]


def _calc_fee_percentile_score(C1: float, all_C1_values: list[float]) -> tuple[int, int]:
    """费率8档动态百分位评分（32分制）"""
    if not all_C1_values or len(all_C1_values) < 2:
        return 20, 4

    sorted_vals = sorted(all_C1_values)
    n = len(sorted_vals)
    rank = 0
    for v in sorted_vals:
        if v <= C1:
            rank += 1
        else:
            break
    percentile = rank / n

    for threshold, score, tier in _FEE_PERCENTILE_TIERS:
        if percentile <= threshold:
            return score, tier
    return 4, 8


def _calc_amount_rank_score(fee_amount: float, all_fee_amounts: list[float]) -> tuple[int, int]:
    """月均金额4档排名评分（13分制）"""
    if not all_fee_amounts or len(all_fee_amounts) < 2:
        return 10, 2

    sorted_vals = sorted(all_fee_amounts)
    n = len(sorted_vals)
    rank = 0
    for v in sorted_vals:
        if v <= fee_amount:
            rank += 1
        else:
            break
    percentile = rank / n

    for threshold, score, tier in _AMOUNT_RANK_TIERS:
        if percentile <= threshold:
            return score, tier
    return 3, 4


# ============================================================
# 派生指标 & 交叉预警
# ============================================================

def _calc_derived_indicators(X1: float, Y1: float, C1: float, benchmark_fee_rate: float) -> dict[str, float]:
    """计算派生指标（V2.1 显式定义）

    fee_ratio = C1 / benchmark_fee_rate：
    - 代表层 benchmark_fee_rate = B1（全国同线费率），阈值 > 200%
    - 地区层 benchmark_fee_rate = A1（分线费率），阈值 > 180%
    """
    income_ratio = X1 / Y1 if Y1 and Y1 != 0 else 0.0
    fee_ratio = C1 / benchmark_fee_rate if benchmark_fee_rate and benchmark_fee_rate != 0 else 0.0
    return {
        "income_ratio": round(income_ratio, 4),
        "fee_ratio": round(fee_ratio, 4),
    }


# 代表层阈值
_REP_THRESHOLDS = {
    "risk_income_ratio": 0.65,
    "concern_income_low": 0.65,
    "concern_income_high": 0.85,
    "fee_ratio_threshold": 2.0,
}

# 地区层阈值
_DISTRICT_THRESHOLDS = {
    "risk_income_ratio": 0.75,
    "concern_income_low": 0.75,
    "concern_income_high": 0.85,
    "fee_ratio_threshold": 1.80,
}


def _classify_output(income_ratio: float, fee_ratio: float, layer: str) -> dict[str, Any]:
    """两维交叉预警判定"""
    thresholds = _REP_THRESHOLDS if layer == "REP" else _DISTRICT_THRESHOLDS
    fee_threshold = thresholds["fee_ratio_threshold"]

    if fee_ratio <= fee_threshold:
        return {"output_class": "NORMAL", "color": "GREEN", "response_level": None, "trigger": False}

    risk_threshold = thresholds["risk_income_ratio"]
    concern_high = thresholds["concern_income_high"]

    if income_ratio < risk_threshold:
        return {"output_class": "RISK", "color": "RED", "response_level": "P0", "trigger": True}
    elif income_ratio < concern_high:
        return {"output_class": "CONCERN", "color": "YELLOW", "response_level": "P1", "trigger": True}
    else:
        return {"output_class": "NORMAL", "color": "GREEN", "response_level": None, "trigger": False}


# ============================================================
# 前置过滤
# ============================================================

_EXCLUSION_THRESHOLD = 500.0  # 月均招待费 < 500元 → 剔除


def _check_exclusion(fee_amount_monthly: float) -> bool:
    return fee_amount_monthly < _EXCLUSION_THRESHOLD


def _check_high_risk_preset(total_fee: float, revenue: float) -> bool:
    return total_fee >= 5000 and revenue <= 0


# ============================================================
# 招待费评分插件
# ============================================================

class EntertainmentScoringPlugin(BaseScoringPlugin):
    """招待费V2.0/V2.1评分插件

    评分结构：
    - 业绩达标（55分，6档阶梯）
    - 费用效率（45分 = 费率32分 + 金额13分）
    - 总分 = 业绩 + 费用（满分100）
    - 交叉预警：income_ratio + fee_ratio → 🔴风险 / ⚠️关注 / 常规
    """
    plugin_type = "ENTERTAINMENT"
    plugin_name = "招待费专项"
    plugin_version = "2.1.0"
    description = "深西康院内招待费快速扫描预警PDCA闭环体系 V2.0/V2.1"

    def get_supported_layers(self) -> list[str]:
        return ["REP", "DISTRICT"]

    def check_exclusion(self, subject: SubjectMetrics) -> bool:
        fee_amount = subject.metrics.get("fee_amount", 0.0)
        return _check_exclusion(fee_amount)

    def check_high_risk_preset(self, subject: SubjectMetrics) -> bool:
        fee_amount = subject.metrics.get("fee_amount", 0.0)
        flow_amount = subject.metrics.get("flow_amount", 0.0)
        return _check_high_risk_preset(fee_amount, flow_amount)

    def score_subject(self, subject: SubjectMetrics, context: dict[str, Any]) -> ScoringResult:
        """评分单个对象（通常由 score_batch 内部调用）"""
        m = subject.metrics
        X1 = m.get("X1", 0.0)
        C1 = m.get("C1", 0.0)
        fee_amount = m.get("fee_amount", 0.0)
        Y1 = m.get("Y1", 0.0)
        A1 = m.get("A1", 0.0)
        B1 = m.get("B1", A1)  # 全国同线费率；向后兼容无 B1 时降级用 A1
        layer = subject.layer
        all_C1 = context.get("all_C1", [C1])
        all_fee_amounts = context.get("all_fee_amounts", [fee_amount])

        # 业绩评分
        s1, perf_label, perf_tier = _calc_performance_score(X1, Y1)
        # 费率百分位评分
        s_fee, fee_pct_tier = _calc_fee_percentile_score(C1, all_C1)
        # 金额排名评分
        s_amt, amt_rank_tier = _calc_amount_rank_score(fee_amount, all_fee_amounts)
        s_fee_total = s_fee + s_amt
        total_score = s1 + s_fee_total

        # 派生指标：代表层用 B1（全国同线费率），地区层用 A1（分线费率）
        benchmark_fee_rate = B1 if layer == "REP" else A1
        derived = _calc_derived_indicators(X1, Y1, C1, benchmark_fee_rate)
        income_ratio = derived["income_ratio"]
        fee_ratio = derived["fee_ratio"]

        # 交叉预警
        classification = _classify_output(income_ratio, fee_ratio, layer)

        # 高风险预判覆盖
        if subject.high_risk_preset:
            classification = {"output_class": "RISK", "color": "RED", "response_level": "P0", "trigger": True}

        return ScoringResult(
            subject_id=subject.subject_id,
            subject_name=subject.subject_name,
            layer=layer,
            period=subject.period,
            total_score=total_score,
            dimension_scores={"performance": s1, "fee_rate": s_fee, "fee_amount": s_amt},
            score_details={
                "s1": s1, "perf_label": perf_label, "perf_tier": perf_tier,
                "s_fee": s_fee, "s_amt": s_amt, "s_fee_total": s_fee_total,
                "fee_percentile_tier": fee_pct_tier, "amount_rank_tier": amt_rank_tier,
            },
            derived_indicators=derived,
            output_class=classification["output_class"],
            color=classification["color"],
            response_level=classification["response_level"],
            trigger=classification["trigger"],
            metrics={
                "X1": X1, "Y1": Y1, "C1": C1, "A1": A1, "B1": B1,
                "fee_amount": fee_amount,
                "flow_amount": m.get("flow_amount", 0.0),
                "feiline": m.get("feiline"),
            },
        )

    def score_batch(self, subjects: list[SubjectMetrics], layer: str, context: dict[str, Any]) -> list[ScoringResult]:
        """批量评分"""
        # 前置过滤
        non_excluded = [s for s in subjects if not s.excluded]
        excluded_ids = {s.subject_id for s in subjects if s.excluded}

        if not non_excluded:
            logger.warning(f"[ENTERTAINMENT/{layer}] 所有对象均被剔除，无评分结果")
            return []

        logger.info(f"[ENTERTAINMENT/{layer}] 评分批量: 总{len(subjects)}人, 非剔除{len(non_excluded)}人, 剔除{len(excluded_ids)}人")

        # 全员C1和fee_amount列表（用于动态百分位）
        all_C1 = [s.metrics.get("C1", 0.0) for s in non_excluded]
        all_fee_amounts = [s.metrics.get("fee_amount", 0.0) for s in non_excluded]

        results: list[ScoringResult] = []

        for subj in non_excluded:
            m = subj.metrics
            # 确定对比基准
            if layer == "DISTRICT" and m.get("feiline"):
                line_subjects = [s for s in non_excluded if s.metrics.get("feiline") == m["feiline"]]
                line_C1 = [s.metrics.get("C1", 0.0) for s in line_subjects]
                line_fees = [s.metrics.get("fee_amount", 0.0) for s in line_subjects]
                batch_context = {**context, "all_C1": line_C1, "all_fee_amounts": line_fees}
            else:
                batch_context = {**context, "all_C1": all_C1, "all_fee_amounts": all_fee_amounts}

            result = self.score_subject(subj, batch_context)
            results.append(result)

        # 统计输出
        risk_count = sum(1 for r in results if r.output_class == "RISK")
        concern_count = sum(1 for r in results if r.output_class == "CONCERN")
        normal_count = sum(1 for r in results if r.output_class == "NORMAL")
        logger.info(
            f"[ENTERTAINMENT/{layer}] 评分完成: "
            f"🔴风险={risk_count}, ⚠️关注={concern_count}, 常规={normal_count}, "
            f"总计={len(results)}"
        )

        return results

    def get_output_schema(self) -> dict[str, Any]:
        """返回招待费输出Schema"""
        from plugins.entertainment.output_schema import EntertainmentOutputSchema
        return EntertainmentOutputSchema().to_dict()

    def update_track_status(self, current_status: str, previous_status: Optional[str]) -> dict[str, Any]:
        """连续月份追踪状态更新"""
        if previous_status is None:
            if current_status == "RISK":
                return {"track_status": "FIRST_RISK", "response_level": "P0", "escalated": False}
            elif current_status == "CONCERN":
                return {"track_status": "FIRST_CONCERN", "response_level": "P1", "escalated": False}
            else:
                return {"track_status": "NORMAL", "response_level": None, "escalated": False}

        if current_status == "RISK":
            if previous_status == "RISK":
                return {"track_status": "CONSECUTIVE_RISK", "response_level": "P0", "escalated": True}
            else:
                return {"track_status": "ESCALATED_TO_P0", "response_level": "P0", "escalated": True}
        elif current_status == "CONCERN":
            if previous_status == "RISK":
                return {"track_status": "IMPROVED", "response_level": "P1", "escalated": False}
            else:
                return {"track_status": "CONSECUTIVE_CONCERN", "response_level": "P1", "escalated": False}
        else:
            if previous_status in ("RISK", "CONCERN"):
                return {"track_status": "IMPROVED", "response_level": None, "escalated": False}
            return {"track_status": "NORMAL", "response_level": None, "escalated": False}


# ============================================================
# 向后兼容函数（供旧代码直接调用）
# ============================================================

_plugin_instance: Optional[EntertainmentScoringPlugin] = None


def _get_plugin() -> EntertainmentScoringPlugin:
    global _plugin_instance
    if _plugin_instance is None:
        _plugin_instance = EntertainmentScoringPlugin()
    return _plugin_instance


def score_batch_legacy(subjects: list[SubjectMetrics], layer: str = "REP") -> list[ScoringResult]:
    """向后兼容的批量评分入口（等同于旧 scoring_service.score_batch）"""
    plugin = _get_plugin()
    return plugin.score_batch(subjects, layer, {})


def get_output_results(results: list[ScoringResult]) -> list[ScoringResult]:
    """仅返回需要输出的结果（🔴风险 + ⚠️关注）"""
    return [r for r in results if r.output_class in ("RISK", "CONCERN")]
