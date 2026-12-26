"""招待费专项诊断插件

从 services/scoring_service.py + data/contracts/reimbursement_stub.py 迁移而来。
V2.0/V2.1 两维评分体系：55%业绩(6档) + 45%费用(8档百分位+4档排名) = 100分
"""
from __future__ import annotations

from plugins.entertainment.scoring import EntertainmentScoringPlugin
from plugins.entertainment.data_adapter import EntertainmentDataAdapter
from plugins.entertainment.output_schema import EntertainmentOutputSchema


def register() -> None:
    """注册招待费插件到全局注册表"""
    from plugins.registry import register_scoring, register_adapter, register_schema

    # 注册评分插件
    scoring = EntertainmentScoringPlugin()
    register_scoring(scoring)

    # 注册数据适配器
    adapter = EntertainmentDataAdapter()
    register_adapter(adapter)

    # 注册输出Schema
    schema = EntertainmentOutputSchema()
    register_schema(schema, project_type="ENTERTAINMENT")
