"""插件注册表 - 按 project_type 查找插件实例

全局注册三类插件：
- ScoringPlugin: 评分插件
- DataAdapter: 数据适配器
- OutputSchema: 输出Schema

通过 project_type（如 "ENTERTAINMENT", "TRAVEL"）统一查找。
"""
from __future__ import annotations

from typing import Any

from loguru import logger

from plugins.base import BaseScoringPlugin, BaseDataAdapter, BaseOutputSchema


# ============================================================
# 全局注册表
# ============================================================

_SCORING_REGISTRY: dict[str, BaseScoringPlugin] = {}
_ADAPTER_REGISTRY: dict[str, BaseDataAdapter] = {}
_SCHEMA_REGISTRY: dict[str, BaseOutputSchema] = {}


# ============================================================
# 注册函数
# ============================================================

def register_scoring(plugin: BaseScoringPlugin) -> None:
    """注册评分插件"""
    if not plugin.plugin_type:
        raise ValueError(f"评分插件缺少 plugin_type: {type(plugin).__name__}")
    if plugin.plugin_type in _SCORING_REGISTRY:
        logger.warning(f"评分插件 {plugin.plugin_type} 已注册，将被覆盖")
    _SCORING_REGISTRY[plugin.plugin_type] = plugin
    logger.info(f"注册评分插件: {plugin.plugin_type} ({plugin.plugin_name})")


def register_adapter(adapter: BaseDataAdapter) -> None:
    """注册数据适配器"""
    if not adapter.adapter_type:
        raise ValueError(f"数据适配器缺少 adapter_type: {type(adapter).__name__}")
    if adapter.adapter_type in _ADAPTER_REGISTRY:
        logger.warning(f"数据适配器 {adapter.adapter_type} 已注册，将被覆盖")
    _ADAPTER_REGISTRY[adapter.adapter_type] = adapter
    logger.info(f"注册数据适配器: {adapter.adapter_type} ({adapter.adapter_name})")


def register_schema(schema: BaseOutputSchema, project_type: str) -> None:
    """注册输出Schema

    Args:
        schema: OutputSchema 实例
        project_type: 项目类型标识（如 "ENTERTAINMENT"）
    """
    if project_type in _SCHEMA_REGISTRY:
        logger.warning(f"输出Schema {project_type} 已注册，将被覆盖")
    _SCHEMA_REGISTRY[project_type] = schema
    logger.info(f"注册输出Schema: {project_type}")


# ============================================================
# 查找函数
# ============================================================

def get_scoring(project_type: str) -> BaseScoringPlugin:
    """按项目类型获取评分插件"""
    if project_type not in _SCORING_REGISTRY:
        available = list(_SCORING_REGISTRY.keys())
        raise KeyError(f"未注册的评分插件: {project_type}; 可用: {available}")
    return _SCORING_REGISTRY[project_type]


def get_adapter(project_type: str) -> BaseDataAdapter:
    """按项目类型获取数据适配器"""
    if project_type not in _ADAPTER_REGISTRY:
        available = list(_ADAPTER_REGISTRY.keys())
        raise KeyError(f"未注册的数据适配器: {project_type}; 可用: {available}")
    return _ADAPTER_REGISTRY[project_type]


def get_schema(project_type: str) -> BaseOutputSchema:
    """按项目类型获取输出Schema"""
    if project_type not in _SCHEMA_REGISTRY:
        available = list(_SCHEMA_REGISTRY.keys())
        raise KeyError(f"未注册的输出Schema: {project_type}; 可用: {available}")
    return _SCHEMA_REGISTRY[project_type]


# ============================================================
# 查询函数
# ============================================================

def list_plugins() -> list[dict[str, Any]]:
    """列出所有已注册插件的元信息"""
    result: list[dict[str, Any]] = []
    all_types = set(_SCORING_REGISTRY.keys()) | set(_ADAPTER_REGISTRY.keys()) | set(_SCHEMA_REGISTRY.keys())
    for pt in sorted(all_types):
        scoring = _SCORING_REGISTRY.get(pt)
        adapter = _ADAPTER_REGISTRY.get(pt)
        result.append({
            "project_type": pt,
            "scoring": {
                "plugin_type": scoring.plugin_type,
                "plugin_name": scoring.plugin_name,
                "plugin_version": scoring.plugin_version,
                "description": scoring.description,
                "supported_layers": scoring.get_supported_layers(),
            } if scoring else None,
            "adapter": {
                "adapter_type": adapter.adapter_type,
                "adapter_name": adapter.adapter_name,
                "supported_layers": adapter.get_supported_layers(),
                "required_fields": adapter.get_required_fields(),
            } if adapter else None,
            "has_schema": pt in _SCHEMA_REGISTRY,
        })
    return result


def has_scoring(project_type: str) -> bool:
    return project_type in _SCORING_REGISTRY


def has_adapter(project_type: str) -> bool:
    return project_type in _ADAPTER_REGISTRY


def has_schema(project_type: str) -> bool:
    return project_type in _SCHEMA_REGISTRY


# ============================================================
# 自动加载内置插件
# ============================================================

def _load_builtin_plugins() -> None:
    """加载内置插件（entertainment 等）"""
    try:
        from plugins.entertainment import register as register_entertainment
        register_entertainment()
        logger.info("内置插件加载完成")
    except Exception as e:
        logger.error(f"加载内置插件失败: {e}")


# 模块导入时自动加载内置插件
_load_builtin_plugins()
