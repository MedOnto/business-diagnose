"""Agent 注册表 - 装饰器注册 + 查询

用法：
    from agents.registry import registry, register_agent

    @register_agent
    class OrchestratorAgent(BaseAgent):
        name = "orchestrator"
        ...

    agent = registry.get("orchestrator")
    all_agents = registry.get_all()
"""
from __future__ import annotations

from threading import Lock
from typing import Optional, Type

from agents.base import BaseAgent


class AgentRegistry:
    """Agent 注册表（线程安全单例）"""

    def __init__(self):
        self._agents: dict[str, BaseAgent] = {}
        self._classes: dict[str, Type[BaseAgent]] = {}
        self._lock = Lock()

    def register(self, agent_cls: Type[BaseAgent]) -> Type[BaseAgent]:
        """注册 Agent 类（装饰器用法）

        注册时实例化一个 Agent，存入注册表。
        """
        with self._lock:
            instance = agent_cls()
            name = instance.name or agent_cls.__name__
            self._agents[name] = instance
            self._classes[name] = agent_cls
        return agent_cls

    def get(self, name: str) -> Optional[BaseAgent]:
        """按名称获取 Agent 实例"""
        return self._agents.get(name)

    def get_class(self, name: str) -> Optional[Type[BaseAgent]]:
        """按名称获取 Agent 类"""
        return self._classes.get(name)

    def get_all(self) -> dict[str, BaseAgent]:
        """获取所有已注册 Agent"""
        return dict(self._agents)

    def list_names(self) -> list[str]:
        """列出所有 Agent 名称"""
        return list(self._agents.keys())

    def list_skills(self) -> dict[str, list[str]]:
        """列出每个 Agent 的 Skill 列表（v1：使用 skill_names）"""
        return {name: getattr(agent, "skill_names", agent.skills) for name, agent in self._agents.items()}

    def clear(self) -> None:
        """清空注册表（测试用）"""
        with self._lock:
            self._agents.clear()
            self._classes.clear()


# 全局单例
registry = AgentRegistry()


def register_agent(agent_cls: Type[BaseAgent]) -> Type[BaseAgent]:
    """装饰器：注册 Agent"""
    return registry.register(agent_cls)


__all__ = ["AgentRegistry", "registry", "register_agent"]
