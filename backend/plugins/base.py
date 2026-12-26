"""诊断项目插件抽象基类

多诊断项目插件化架构的核心接口定义：
- BaseScoringPlugin: 评分插件接口（每个诊断项目实现自己的评分逻辑）
- BaseDataAdapter: 数据适配器接口（每个诊断项目定义自己的数据获取方式）
- BaseOutputSchema: 输出Schema定义（描述诊断卡片的展示字段与灯色规则）

新诊断项目接入只需继承这三个基类并实现具体逻辑。
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional


# ============================================================
# 通用数据结构
# ============================================================

@dataclass
class SubjectMetrics:
    """通用诊断对象指标（键值对形式，由数据适配器填充）"""
    subject_id: str
    subject_name: str
    layer: str          # 层级标识，如 "REP", "DISTRICT", "REGION"
    period: str
    metrics: dict[str, Any] = field(default_factory=dict)

    # 前置状态
    excluded: bool = False
    high_risk_preset: bool = False


@dataclass
class ScoringResult:
    """通用评分结果"""
    subject_id: str
    subject_name: str
    layer: str
    period: str

    # 评分
    total_score: int = 0
    dimension_scores: dict[str, int] = field(default_factory=dict)  # 各维度得分
    score_details: dict[str, Any] = field(default_factory=dict)     # 评分明细

    # 派生指标
    derived_indicators: dict[str, float] = field(default_factory=dict)

    # 输出分类
    output_class: str = "NORMAL"   # 由插件定义，如 RISK / CONCERN / NORMAL
    color: str = "GREEN"           # RED / YELLOW / GREEN / BLACK
    response_level: Optional[str] = None  # P0 / P1 / None

    # 触发与处置
    trigger: bool = False
    track_status: str = ""

    # 原始指标快照
    metrics: dict[str, Any] = field(default_factory=dict)


# ============================================================
# 评分插件基类
# ============================================================

class BaseScoringPlugin(ABC):
    """评分插件接口 - 每个诊断项目实现自己的评分逻辑

    示例：
        class EntertainmentScoringPlugin(BaseScoringPlugin):
            plugin_type = "ENTERTAINMENT"
            ...
    """
    plugin_type: str = ""
    plugin_name: str = ""
    plugin_version: str = "1.0.0"
    description: str = ""

    @abstractmethod
    def score_subject(self, subject: SubjectMetrics, context: dict[str, Any]) -> ScoringResult:
        """评分单个诊断对象

        Args:
            subject: 诊断对象（含原始指标）
            context: 运行上下文（含全员数据、基准数据等）

        Returns:
            ScoringResult 评分结果
        """

    @abstractmethod
    def score_batch(self, subjects: list[SubjectMetrics], layer: str, context: dict[str, Any]) -> list[ScoringResult]:
        """批量评分

        Args:
            subjects: 诊断对象列表
            layer: 层级（如 "REP", "DISTRICT"）
            context: 运行上下文

        Returns:
            ScoringResult 列表
        """

    @abstractmethod
    def get_output_schema(self) -> dict[str, Any]:
        """返回该项目的输出字段定义（供前端动态渲染）

        Returns:
            {
                "fields": [...],
                "color_rules": {...},
                "classification_rules": {...},
            }
        """

    def get_supported_layers(self) -> list[str]:
        """返回支持的层级列表（子类可覆盖）"""
        return ["REP"]

    def check_exclusion(self, subject: SubjectMetrics) -> bool:
        """前置剔除判断（子类可覆盖，默认不剔除）"""
        return False

    def check_high_risk_preset(self, subject: SubjectMetrics) -> bool:
        """高风险预判（子类可覆盖）"""
        return False

    def update_track_status(self, current_status: str, previous_status: Optional[str]) -> dict[str, Any]:
        """连续月份追踪状态更新（子类可覆盖）

        Returns:
            {"track_status": ..., "response_level": ..., "escalated": ...}
        """
        return {"track_status": "NORMAL", "response_level": None, "escalated": False}


# ============================================================
# 数据适配器基类
# ============================================================

class BaseDataAdapter(ABC):
    """数据适配器接口 - 每个诊断项目定义自己的数据获取方式

    数据适配器负责从底层数据源（stub/真实系统）获取原始指标数据，
    并转换为评分插件可消费的格式。
    """
    adapter_type: str = ""
    adapter_name: str = ""

    @abstractmethod
    def fetch_metrics(self, period: str, subject_ids: list[str], layer: str) -> list[dict[str, Any]]:
        """获取诊断对象的原始指标数据

        Args:
            period: 诊断周期（如 "2026-07"）
            subject_ids: 诊断对象ID列表
            layer: 层级

        Returns:
            指标数据列表，每个元素为 {subject_id, subject_name, ...指标字段}
        """

    @abstractmethod
    def get_supported_layers(self) -> list[str]:
        """返回支持的层级列表"""

    @abstractmethod
    def validate_metrics(self, metrics: dict[str, Any]) -> list[str]:
        """校验指标数据完整性

        Args:
            metrics: 单个对象的指标数据

        Returns:
            缺失字段列表（空列表表示完整）
        """

    def get_required_fields(self) -> list[str]:
        """返回必需的指标字段名称列表（子类应覆盖）"""
        return []

    def get_metric_descriptions(self) -> dict[str, str]:
        """返回指标字段的中文描述（子类可覆盖）"""
        return {}


# ============================================================
# 输出Schema基类
# ============================================================

class BaseOutputSchema(ABC):
    """输出Schema定义 - 描述诊断卡片的展示字段与规则"""

    @abstractmethod
    def get_fields(self) -> list[dict[str, Any]]:
        """返回展示字段列表

        Returns:
            [
                {
                    "name": "field_name",
                    "label": "字段中文名",
                    "type": "number|percent|text|badge",
                    "format": "0.00|0.0%",
                    "group": "业绩维度|费用维度|综合",
                    "description": "字段说明",
                },
                ...
            ]
        """

    @abstractmethod
    def get_color_rules(self) -> dict[str, dict[str, Any]]:
        """返回灯色规则

        Returns:
            {
                "RED": {"label": "风险", "icon": "🔴", "badge": "bg-red-50 ..."},
                "YELLOW": {"label": "关注", "icon": "⚠️", "badge": "bg-yellow-50 ..."},
                "GREEN": {"label": "常规", "icon": "✅", "badge": "bg-green-50 ..."},
            }
        """

    @abstractmethod
    def get_classification_rules(self) -> dict[str, Any]:
        """返回输出分类规则

        Returns:
            {
                "RISK": {"label": "风险", "color": "RED", "response_level": "P0"},
                "CONCERN": {"label": "关注", "color": "YELLOW", "response_level": "P1"},
                "NORMAL": {"label": "常规", "color": "GREEN", "response_level": None},
            }
        """

    def to_dict(self) -> dict[str, Any]:
        """导出完整Schema为字典（供API返回）"""
        return {
            "fields": self.get_fields(),
            "color_rules": self.get_color_rules(),
            "classification_rules": self.get_classification_rules(),
        }
