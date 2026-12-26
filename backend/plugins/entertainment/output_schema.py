"""招待费输出Schema定义

定义招待费诊断项目的输出字段、灯色规则、分类规则。
前端根据此Schema动态渲染诊断卡片。
"""
from __future__ import annotations

from typing import Any

from plugins.base import BaseOutputSchema


class EntertainmentOutputSchema(BaseOutputSchema):
    """招待费V2.0/V2.1 输出Schema"""

    def get_fields(self) -> list[dict[str, Any]]:
        return [
            # 综合
            {
                "name": "total_score",
                "label": "综合得分",
                "type": "number",
                "format": "0",
                "group": "综合",
                "description": "业绩+费用总分（满分100）",
            },
            {
                "name": "output_class",
                "label": "输出分类",
                "type": "badge",
                "format": None,
                "group": "综合",
                "description": "RISK / CONCERN / NORMAL",
            },
            {
                "name": "color",
                "label": "灯色",
                "type": "badge",
                "format": None,
                "group": "综合",
                "description": "RED / YELLOW / GREEN",
            },
            {
                "name": "response_level",
                "label": "响应等级",
                "type": "badge",
                "format": None,
                "group": "综合",
                "description": "P0 / P1 / 无",
            },
            # 业绩维度
            {
                "name": "s1",
                "label": "业绩得分",
                "type": "number",
                "format": "0",
                "group": "业绩维度",
                "description": "6档阶梯制（满分55）",
            },
            {
                "name": "perf_label",
                "label": "业绩评价",
                "type": "text",
                "format": None,
                "group": "业绩维度",
                "description": "优秀/接近达标/进度良好/一般/偏慢/严重滞后",
            },
            {
                "name": "X1",
                "label": "流向完成率",
                "type": "percent",
                "format": "0.0%",
                "group": "业绩维度",
                "description": "实际流向 / M2目标",
            },
            {
                "name": "Y1",
                "label": "基准完成率",
                "type": "percent",
                "format": "0.0%",
                "group": "业绩维度",
                "description": "区域/分线平均完成率",
            },
            # 费用维度
            {
                "name": "s_fee_total",
                "label": "费用得分",
                "type": "number",
                "format": "0",
                "group": "费用维度",
                "description": "费率+金额总分（满分45）",
            },
            {
                "name": "C1",
                "label": "招待费率",
                "type": "percent",
                "format": "0.00%",
                "group": "费用维度",
                "description": "月均招待费 / 实际流向金额",
            },
            {
                "name": "A1",
                "label": "基准费率",
                "type": "percent",
                "format": "0.00%",
                "group": "费用维度",
                "description": "区域/分线平均招待费率",
            },
            {
                "name": "fee_amount",
                "label": "月均招待费",
                "type": "number",
                "format": "0,0.00",
                "group": "费用维度",
                "description": "月均招待费金额（元）",
            },
            # 派生指标
            {
                "name": "income_ratio",
                "label": "业绩比率",
                "type": "number",
                "format": "0.00",
                "group": "派生指标",
                "description": "X1 / Y1",
            },
            {
                "name": "fee_ratio",
                "label": "费率比率",
                "type": "number",
                "format": "0.00",
                "group": "派生指标",
                "description": "C1 / A1",
            },
        ]

    def get_color_rules(self) -> dict[str, dict[str, Any]]:
        return {
            "RED": {
                "label": "风险",
                "icon": "🔴",
                "badge": "bg-red-50 text-red-700 border-red-200",
                "description": "业绩严重滞后 + 费率超标",
            },
            "YELLOW": {
                "label": "关注",
                "icon": "⚠️",
                "badge": "bg-yellow-50 text-yellow-700 border-yellow-200",
                "description": "业绩偏低 + 费率偏高",
            },
            "GREEN": {
                "label": "常规",
                "icon": "✅",
                "badge": "bg-green-50 text-green-700 border-green-200",
                "description": "正常管理范围",
            },
        }

    def get_classification_rules(self) -> dict[str, Any]:
        return {
            "RISK": {
                "label": "风险",
                "color": "RED",
                "response_level": "P0",
                "description": "需立即处置，P0升级",
            },
            "CONCERN": {
                "label": "关注",
                "color": "YELLOW",
                "response_level": "P1",
                "description": "需反馈确认，P1跟进",
            },
            "NORMAL": {
                "label": "常规",
                "color": "GREEN",
                "response_level": None,
                "description": "正常管理，不输出",
            },
        }
