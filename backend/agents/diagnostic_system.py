"""业务诊断系统 Agent（v2 架构 - 单 Agent 多 AI 顾问 Skills）

v2 架构改造（2026-07-25）：
- 替代 v1 的 4 Agent × 17 Skills 架构
- 单一总 Agent = DiagnosticSystemAgent
- 持有 5 个 LLM 顾问 Skill：
  * metric_advisor     - 指标配置助手（自然语言 → 填表）
  * rule_advisor       - 规则生成助手（自然语言 → DSL）
  * strategy_advisor   - 策略配置助手（自然语言 → 工作流）
  * report_narrator    - 报告解读生成（数据 → 业务表述）
  * case_explainer     - 诊断信号解释（为什么 + 怎么做）

设计理念：
- 业务诊断系统 = 一个 Agent
- 各种 AI 技能 = 帮运营中心/各中心高级经理干活
- Skill 必须是 LLM 顾问，不是规则包装
- 招待费诊断打样

服务对象：
- 运营中心（管理整个诊断体系）
- 各中心高级经理（配置业务诊断）
- 一线代表（查看诊断结果）
"""
from __future__ import annotations

from typing import Any, Optional

from loguru import logger

from agents.base import AgentContext, AgentOutput, BaseAgent
from agents.registry import register_agent
from tools.registry import registry as tool_registry


@register_agent
class DiagnosticSystemAgent(BaseAgent):
    """业务诊断系统 Agent

    业务诊断体系的统一入口 Agent，承载 5 个 LLM 驱动的 AI 顾问 Skill。
    替代 v1 的 master / diagnosis / guard / general 4 个分散 Agent。
    """

    name = "diagnostic_system"
    description = (
        "业务诊断系统 AI 助手：协助运营中心/各中心高级经理"
        "配置指标、生成规则、起草策略、解读报告、解释诊断信号"
    )

    # 5 个 AI 顾问 Skill
    skill_names = [
        "metric_advisor",
        "rule_advisor",
        "strategy_advisor",
        "report_narrator",
        "case_explainer",
    ]

    # 各 Skill 对应的工具（供 LLM 调用拿数据）
    # 2026-07-25 修复：此前这些仅是"规划中的 LLM 工具名"，无任何实现。
    # 现在全部在 backend/tools/impl.py 中落地（注册到 tool_registry），
    # 并经 BaseAgent.execute_skill 注入 Skill 的 ctx["tool_caller"]。
    tool_names = [
        # 通用
        "query_project_versions",
        "query_subject_taxonomy",
        "query_domain_taxonomy",
        # metric_advisor
        "query_metric_list",
        "query_existing_metric",
        "validate_metric_formula",
        # rule_advisor
        "query_existing_rules",
        "query_rule_dsl_examples",
        "validate_rule_dsl",
        # strategy_advisor
        "query_existing_strategies",
        "query_workflow_templates",
        "validate_strategy_spec",
        # report_narrator
        "query_diagnostic_run",
        "query_signals_by_run",
        "query_metric_snapshots",
        "query_signals_summary",
        # case_explainer
        "query_case",
        "query_case_evidence",
        "query_related_cases",
        "query_subject_history",
        "write_case_comment",
    ]

    # 每个 Skill 的 metadata（路由用）
    SKILL_INTENT_MAP = {
        "metric_advisor": [
            "metric_config", "add_metric", "create_metric", "指标配置",
            "新增指标", "帮我配指标", "我想监控", "添加一个指标",
        ],
        "rule_advisor": [
            "rule_config", "add_rule", "create_rule", "规则配置",
            "新增规则", "帮我写规则", "判定规则", "生成规则",
        ],
        "strategy_advisor": [
            "strategy_config", "add_strategy", "create_strategy", "策略配置",
            "工作流", "审批流", "响应动作", "帮我写策略",
        ],
        "report_narrator": [
            "report_narrate", "generate_report", "report_explain",
            "生成报告", "报告解读", "AI 解读", "业务表述",
        ],
        "case_explainer": [
            "case_explain", "explain_signal", "explain_case",
            "解释诊断", "为什么红", "为什么黄", "为什么黑", "AI 解释",
            "解释 case", "解释这个", "解释该 case", "解释该信号",
            "case 解释", "case_explainer",
        ],
    }

    async def execute(self, ctx: AgentContext) -> AgentOutput:
        """主入口：根据 intent 路由到对应 Skill

        Args:
            ctx: AgentContext，其中 inputs 必含：
                - intent: Skill intent（如 "metric_config"）
                - user_input: 用户自然语言输入
                - 可选: project_version_id / run_id / case_id

        Returns:
            AgentOutput，其中 artifacts 包含：
                - skill_name: 命中的 Skill 名
                - draft: AI 生成的草稿
                - explanation: AI 的自然语言解释
        """
        intent = ctx.inputs.get("intent", "general")
        user_input = ctx.inputs.get("user_input", "")

        # 1. intent 路由到 Skill
        skill_name = self._route_skill(intent, user_input)
        if not skill_name:
            return AgentOutput(
                conclusion="未能识别 Skill 意图",
                suggestions=[
                    "请明确指定要使用的 AI 助手：",
                    "- metric_advisor: 帮我配指标",
                    "- rule_advisor: 帮我生成规则",
                    "- strategy_advisor: 帮我起草策略",
                    "- report_narrator: 帮我生成报告解读",
                    "- case_explainer: 帮我解释诊断信号",
                ],
                confidence=0.0,
                human_review_required=False,
            )

        # 2. 构造 Skill 上下文
        skill_ctx = {
            "user_input": user_input,
            "intent": intent,
            "project_version_id": ctx.project_version_id,
            "run_id": ctx.run_id,
            "case_id": ctx.inputs.get("case_id"),
            "agent_id": self.name,
            "agent_class": self.__class__.__name__,
            "trace_id": ctx.trace_id,
        }

        # 3. 执行 Skill（把声明的工具名解析为真实工具并注入）
        tools = tool_registry.for_names(self.tool_names)
        logger.info(f"[diagnostic_system] 路由到 {skill_name} (intent={intent}), 工具数={len(tools)}")
        result = await self.execute_skill(skill_name, skill_ctx, tools=tools, trace_id=ctx.trace_id)

        # 4. 包装结果
        return AgentOutput(
            conclusion=f"AI 助手 {skill_name} 已生成草稿，请在 UI 中确认后保存",
            facts=[result] if result else [],
            artifacts={
                "skill_name": skill_name,
                "draft": result.get("draft", {}) if isinstance(result, dict) else {},
                "explanation": result.get("explanation", "") if isinstance(result, dict) else "",
                "context": result.get("context", {}) if isinstance(result, dict) else {},
            },
            confidence=0.9,
            human_review_required=True,  # AI 草稿必须人审才能落库
        )

    def _route_skill(self, intent: str, user_input: str) -> Optional[str]:
        """根据 intent / user_input 路由到 Skill

        优先级：
        1. intent 精确匹配 → 命中
        2. user_input 关键词模糊匹配 → 命中
        3. 都未命中 → None
        """
        intent_lower = (intent or "").lower().strip()
        user_input_lower = (user_input or "").lower().strip()

        # 1. intent 精确匹配
        for skill_name, intents in self.SKILL_INTENT_MAP.items():
            for i in intents:
                if i.lower() == intent_lower:
                    return skill_name

        # 2. user_input 关键词模糊匹配（仅当 user_input 非空，避免空串 "" ∈ 任意意图而误命中）
        if user_input_lower:
            for skill_name, intents in self.SKILL_INTENT_MAP.items():
                for i in intents:
                    if i.lower() in user_input_lower or user_input_lower in i.lower():
                        return skill_name

        # 3. 未命中
        return None

    def list_skill_intents(self) -> dict[str, list[str]]:
        """返回所有 Skill 及其 intent 列表（前端展示用）"""
        return dict(self.SKILL_INTENT_MAP)


__all__ = ["DiagnosticSystemAgent"]
