"""工具层包入口

导入本包即完成工具注册（tools.impl._register_all）。
"""
from __future__ import annotations

from tools.registry import (
    ToolCaller,
    ToolRegistry,
    ToolResult,
    ToolSpec,
    get_tool_caller,
    registry,
)

# 触发注册
from tools import impl as _impl  # noqa: F401  (import side-effect: 注册工具)

__all__ = [
    "ToolResult",
    "ToolSpec",
    "ToolRegistry",
    "ToolCaller",
    "registry",
    "get_tool_caller",
    "impl",
]
