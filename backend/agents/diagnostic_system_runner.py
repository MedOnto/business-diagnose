"""v2 单一 Agent 便捷调用函数

v2 架构不再使用 LangGraph 4 节点编排，直接调用 DiagnosticSystemAgent。

对外提供：
- run_advisor(intent, user_input, ...) - 调 AI 顾问 Skill
- list_advisor_skills() - 列出所有可用的 AI 顾问 Skill
"""
from __future__ import annotations

from typing import Any, Optional

from loguru import logger

from agents.base import AgentContext, AgentOutput
from agents.registry import registry


async def run_advisor(
    *,
    intent: str,
    user_input: str,
    project_version_id: Optional[str] = None,
    run_id: Optional[str] = None,
    case_id: Optional[str] = None,
    trace_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> AgentOutput:
    """调 AI 顾问 Skill 生成草稿

    Args:
        intent: Skill intent（如 "metric_config" / "rule_config" / "case_explain"）
        user_input: 用户自然语言输入
        project_version_id: 项目版本 ID（可选）
        run_id: 诊断运行 ID（report_narrator 用）
        case_id: 案例 ID（case_explainer 用）
        trace_id: 追踪 ID（用于 audit_ai_generation 落库）
        user_id: 触发用户 ID

    Returns:
        AgentOutput，其中 artifacts 包含：
            - skill_name: 命中的 Skill 名
            - draft: AI 生成的草稿
            - explanation: AI 的自然语言解释
            - context: DB 上下文
    """
    agent = registry.get("diagnostic_system")
    if not agent:
        logger.error("DiagnosticSystemAgent 未注册")
        return AgentOutput.error("DiagnosticSystemAgent 未注册")

    ctx = AgentContext(
        run_id=run_id or "",
        project_version_id=project_version_id or "",
        period="",
        scope={},
        trace_id=trace_id,
        user_id=user_id,
        inputs={
            "intent": intent,
            "user_input": user_input,
            "case_id": case_id,
        },
    )
    return await agent.execute(ctx)


def list_advisor_skills() -> dict[str, list[str]]:
    """列出所有可用的 AI 顾问 Skill 及其 intent

    Returns:
        {skill_name: [intent1, intent2, ...]}
    """
    agent = registry.get("diagnostic_system")
    if not agent or not hasattr(agent, "list_skill_intents"):
        return {}
    return agent.list_skill_intents()


__all__ = ["run_advisor", "list_advisor_skills"]
