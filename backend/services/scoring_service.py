"""评分服务 - 薄代理层

V2.0+ 多诊断项目插件化架构：
- 根据 project_type 路由到对应评分插件
- 默认使用 ENTERTAINMENT 插件（向后兼容）

旧接口（score_batch_legacy / get_output_results 等）保留兼容，
内部转发到 entertainment 插件。
"""
from __future__ import annotations

from typing import Any, Optional

from loguru import logger

# 从插件基类导入通用数据结构（向后兼容）
from plugins.base import SubjectMetrics, ScoringResult
from plugins.registry import get_scoring


# ============================================================
# 通用评分入口（按 project_type 路由）
# ============================================================

def score_batch(
    subjects: list[SubjectMetrics],
    layer: str = "REP",
    project_type: str = "ENTERTAINMENT",
    **context: Any,
) -> list[ScoringResult]:
    """批量评分（按项目类型路由到对应插件）

    Args:
        subjects: 诊断对象列表
        layer: 层级（如 "REP", "DISTRICT"）
        project_type: 项目类型（如 "ENTERTAINMENT", "TRAVEL"）
        **context: 额外上下文参数

    Returns:
        ScoringResult 列表
    """
    plugin = get_scoring(project_type)
    return plugin.score_batch(subjects, layer, context)


def get_output_results(results: list[ScoringResult]) -> list[ScoringResult]:
    """仅返回需要输出的结果（🔴风险 + ⚠️关注）

    通用逻辑：过滤 output_class 为 RISK 或 CONCERN 的结果。
    """
    return [r for r in results if r.output_class in ("RISK", "CONCERN")]


# ============================================================
# 向后兼容接口（旧代码直接调用）
# ============================================================

def score_batch_legacy(
    subjects: list[SubjectMetrics],
    layer: str = "REP",
) -> list[ScoringResult]:
    """向后兼容的批量评分入口（等同于旧 scoring_service.score_batch）

    内部转发到 ENTERTAINMENT 插件。
    """
    return score_batch(subjects, layer, project_type="ENTERTAINMENT")


# ============================================================
# 旧数据结构兼容（直接 re-export）
# ============================================================

# SubjectMetrics 和 ScoringResult 现在从 plugins.base 导入
# 旧代码中 from services.scoring_service import SubjectMetrics, ScoringResult 仍然可用


# ============================================================
# 查询函数
# ============================================================

def get_output_schema(project_type: str = "ENTERTAINMENT") -> dict[str, Any]:
    """获取指定项目类型的输出Schema"""
    plugin = get_scoring(project_type)
    return plugin.get_output_schema()


def update_track_status(
    current_status: str,
    previous_status: Optional[str],
    project_type: str = "ENTERTAINMENT",
) -> dict[str, Any]:
    """连续月份追踪状态更新"""
    plugin = get_scoring(project_type)
    return plugin.update_track_status(current_status, previous_status)
