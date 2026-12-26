"""诊断项目插件系统

多诊断项目插件化架构：
- base: 抽象基类（BaseScoringPlugin / BaseDataAdapter / BaseOutputSchema）
- registry: 插件注册表（按 project_type 查找）
- entertainment: 招待费专项插件（V2.0 两维评分体系）

新诊断项目接入：
1. 在 plugins/<project_type>/ 下创建 scoring.py / data_adapter.py / output_schema.py
2. 实现 register() 函数注册到全局注册表
3. 前端根据 output_schema 自动适配渲染
"""
from __future__ import annotations

from plugins.base import (
    BaseScoringPlugin,
    BaseDataAdapter,
    BaseOutputSchema,
    SubjectMetrics,
    ScoringResult,
)
from plugins.registry import (
    register_scoring,
    register_adapter,
    register_schema,
    get_scoring,
    get_adapter,
    get_schema,
    list_plugins,
    has_scoring,
    has_adapter,
    has_schema,
)

__all__ = [
    # 基类
    "BaseScoringPlugin",
    "BaseDataAdapter",
    "BaseOutputSchema",
    "SubjectMetrics",
    "ScoringResult",
    # 注册表
    "register_scoring",
    "register_adapter",
    "register_schema",
    "get_scoring",
    "get_adapter",
    "get_schema",
    "list_plugins",
    "has_scoring",
    "has_adapter",
    "has_schema",
]
