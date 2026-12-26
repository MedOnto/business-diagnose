"""AI 顾问工具层（Tool Layer）—— 把 diagnostic_system.py 中声明的 tool_names 落地为真实可调用的工具

背景（v2 架构问题修复）：
- diagnostic_system.py 的 tool_names 列出的是"规划中的 LLM 工具名"，此前没有任何实现
  （skills 直接 import services.* 或裸写 SQL，且引用的 list_metrics / case_evidence /
  case_comment / metric_value 等在代码库中并不存在 → 静默失败、数据永远为空）
- 本模块提供统一的工具协议、注册表与调用器，让 Agent 声明的 tool_names 真正可用，
  并让 Skill 通过 ctx["tool_caller"] 以受控方式取数，避免散落的、带错的裸 SQL。

工具调用约定：
- 每个工具是一个 async 函数：async def handler(params: dict) -> ToolResult
- ToolResult.ok / ToolResult.data / ToolResult.error
- ToolCaller.call(name, **kwargs) 透传给 handler
- Agent 持有 tool_names，运行时用 ToolRegistry.for_names() 解析为真实工具列表，
  经 BaseAgent.execute_skill 注入到 Skill 的 ctx["tool_caller"]
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional


@dataclass
class ToolResult:
    """工具执行结果（统一结构）"""

    ok: bool
    data: Any = None
    error: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "data": self.data, "error": self.error}


@dataclass
class ToolSpec:
    """工具元信息 + 处理器

    parameters: 给 LLM 用的 JSON-Schema 风格参数描述（仅文档/未来 function-calling 用）
    handler: async (params: dict) -> ToolResult
    """

    name: str
    description: str
    handler: Callable[[dict], Awaitable[ToolResult]]
    parameters: dict[str, Any] = field(default_factory=dict)
    # 该工具归属的 Skill（用于 allowed_tools 白名单校验）
    owner_skill: Optional[str] = None


class ToolRegistry:
    """工具注册表（单例）"""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> ToolSpec:
        if spec.name in self._tools:
            raise ValueError(f"工具重复注册: {spec.name}")
        self._tools[spec.name] = spec
        return spec

    def get(self, name: str) -> Optional[ToolSpec]:
        return self._tools.get(name)

    def all(self) -> list[ToolSpec]:
        return list(self._tools.values())

    def names(self) -> list[str]:
        return list(self._tools.keys())

    def for_names(self, names: list[str]) -> list[ToolSpec]:
        """按 Agent 声明的 tool_names 解析为真实工具子集（不存在的忽略并告警）"""
        resolved: list[ToolSpec] = []
        for n in names:
            spec = self._tools.get(n)
            if spec:
                resolved.append(spec)
            else:
                # 声明了但未实现：明确暴露，避免"看不见的失效"
                from loguru import logger

                logger.warning(f"[ToolRegistry] Agent 声明了未实现的工具: {n}")
        return resolved

    def for_skill(self, skill_name: str) -> list[ToolSpec]:
        """按 owner_skill 取某 Skill 的全部工具（用于 allowed_tools 校验）"""
        return [t for t in self._tools.values() if t.owner_skill == skill_name]


class ToolCaller:
    """工具调用器：Skill 通过它调用工具（白名单由 Agent 层已过滤）"""

    def __init__(self, tools: list[ToolSpec]) -> None:
        self._by_name = {t.name: t for t in tools}

    def has(self, name: str) -> bool:
        return name in self._by_name

    def available(self) -> list[str]:
        return list(self._by_name.keys())

    async def call(self, name: str, **kwargs: Any) -> ToolResult:
        spec = self._by_name.get(name)
        if not spec:
            return ToolResult(ok=False, error=f"工具不可用: {name}（未在 Agent tool_names 中声明）")
        try:
            return await spec.handler(kwargs)
        except Exception as e:  # 工具自身异常不应击穿 Skill
            from loguru import logger

            logger.exception(f"[ToolCaller] 工具 {name} 执行异常: {e}")
            return ToolResult(ok=False, error=f"{type(e).__name__}: {e}")


# 全局单例
registry = ToolRegistry()


def get_tool_caller(names: list[str]) -> ToolCaller:
    """根据 Agent 声明的 tool_names 构建一个 ToolCaller"""
    return ToolCaller(registry.for_names(names))


__all__ = [
    "ToolResult",
    "ToolSpec",
    "ToolRegistry",
    "ToolCaller",
    "registry",
    "get_tool_caller",
]
