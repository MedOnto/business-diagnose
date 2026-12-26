"""业务诊断 Agent 包（v2 单 Agent 多 AI 顾问 Skills 架构）

v2 架构升级（2026-07-25）：
- 替代 v1 的 4 Agent × 17 Skills 架构
- 单一总 Agent = DiagnosticSystemAgent
- 持有 5 个 LLM 顾问 Skill：
  * metric_advisor     - 指标配置助手（自然语言 → 填表）
  * rule_advisor       - 规则生成助手（自然语言 → DSL）
  * strategy_advisor   - 策略配置助手（自然语言 → 工作流）
  * report_narrator    - 报告解读生成（数据 → 业务表述）
  * case_explainer     - 诊断信号解释（为什么 + 怎么做）

v1 旧架构（已废弃，仅保留兼容）：
- master / diagnosis / guard / general 4 Agent
- 17 个 v1 Skill 全部 [DEPRECATED]

用法：
    from agents import get_agent, run_advisor
    agent = get_agent("diagnostic_system")
    result = await run_advisor(
        intent="metric_config",
        user_input="我要监控华南区代表的招待费月异常",
    )
"""
from __future__ import annotations

# 导入基类与注册表
from agents.base import AgentContext, AgentOutput, BaseAgent
from agents.registry import registry, register_agent

# 导入 v2 单一 Agent（触发注册）
from agents.diagnostic_system import DiagnosticSystemAgent

# 导入便捷函数（不再依赖 LangGraph）
from agents.diagnostic_system_runner import run_advisor, list_advisor_skills

# 兼容旧导入：保留 v1 graph 接口（但已简化为直接 execute）
from agents.graph import build_diagnostic_graph, run_diagnostic, DiagnosticState


def get_agent(name: str) -> BaseAgent | None:
    """按名称获取 Agent 实例"""
    return registry.get(name)


def list_agents() -> dict[str, BaseAgent]:
    """列出所有已注册 Agent"""
    return registry.get_all()


def list_skills() -> dict[str, list[str]]:
    """列出每个 Agent 的 Skill 列表"""
    return registry.list_skills()


__all__ = [
    "BaseAgent",
    "AgentContext",
    "AgentOutput",
    "registry",
    "register_agent",
    "get_agent",
    "list_agents",
    "list_skills",
    "build_diagnostic_graph",
    "run_diagnostic",
    "DiagnosticState",
    # v2 新 API
    "run_advisor",
    "list_advisor_skills",
    # v2 单一 Agent
    "DiagnosticSystemAgent",
]
