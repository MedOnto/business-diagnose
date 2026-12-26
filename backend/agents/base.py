"""Agent 基类 - 统一抽象 + 结构化输出

架构师方案 4.1 Agent 运行原则：
- 总控 Agent 仅负责任务规划与状态推进；业务计算委托确定性服务
- 每个 Agent 最小权限工具集、独立服务账号和项目/组织上下文
- Agent 输出结构化 Schema：结论 / 事实证据 / 规则引用 / 推测 / 建议 / 置信度 / 需人审项
- 所有生成内容先经事实校验、权限裁剪、敏感信息脱敏和合规守卫，再对人可见
- 任何规则变更仅产生 RuleChangeProposal，不得自动发布
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

logger = logging.getLogger(__name__)


# ============================================================
# Agent 上下文与输出
# ============================================================

@dataclass
class AgentContext:
    """Agent 执行上下文

    由编排器（graph.py）在每个节点注入。上游 Agent 的输出可通过 upstream 访问。
    """
    run_id: str
    project_version_id: str
    period: str
    scope: dict[str, Any] = field(default_factory=dict)  # 对象范围选择器
    org_snapshot_id: Optional[str] = None
    trace_id: Optional[str] = None
    user_id: Optional[str] = None  # 触发用户
    # 输入数据（批次ID / 对象列表 / 配置等）
    inputs: dict[str, Any] = field(default_factory=dict)
    # 上游 Agent 产出（agent_name -> AgentOutput）
    upstream: dict[str, "AgentOutput"] = field(default_factory=dict)
    # 共享状态（LangGraph State 镜像）
    state: dict[str, Any] = field(default_factory=dict)

    def get_upstream(self, name: str) -> Optional["AgentOutput"]:
        return self.upstream.get(name)


@dataclass
class AgentOutput:
    """Agent 输出（架构师 4.1 结构化 Schema）

    所有 Agent 必须返回此结构。LLM 不可用时，agent 可降级为
    "规则结果 + 模板文本"，confidence 降低，human_review_required=True。
    """
    conclusion: str = ""              # 结论
    facts: list[dict] = field(default_factory=list)        # 事实证据
    rule_refs: list[dict] = field(default_factory=list)    # 规则引用
    hypotheses: list[str] = field(default_factory=list)    # 推测（明确标记）
    suggestions: list[str] = field(default_factory=list)   # 建议
    confidence: float = 0.0           # 0-1
    human_review_required: bool = False  # 需人审项
    artifacts: dict[str, Any] = field(default_factory=dict)  # 产出制品
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "conclusion": self.conclusion,
            "facts": self.facts,
            "ruleRefs": self.rule_refs,
            "hypotheses": self.hypotheses,
            "suggestions": self.suggestions,
            "confidence": self.confidence,
            "humanReviewRequired": self.human_review_required,
            "artifacts": self.artifacts,
            "errors": self.errors,
        }

    @classmethod
    def error(cls, msg: str) -> "AgentOutput":
        return cls(conclusion=f"执行失败: {msg}", errors=[msg], confidence=0.0)


# ============================================================
# Agent 抽象基类
# ============================================================

class BaseAgent(ABC):
    """所有 Agent 的抽象基类

    子类必须：
    1. 设置 name / description / skill_names / tool_names 类属性
    2. 实现 execute(ctx) 异步方法
    3. 遵循"规则优先，LLM 增强"原则：LLM 不可用时降级

    v1 Agent+Skills 架构（参考 crossborder）：
    - skill_names: Agent 持有的 Skill 名列表（可加载对象）
    - tool_names: Agent 可用的工具名列表
    - execute_skill(): 二级路由（按 intent → Skill → execute_with_tools）
    - _select_skill(): 按 intent 选 Skill
    - 失败兜底：Skill 不可用时降级到 execute_with_tools
    """
    name: str = ""
    description: str = ""
    # v1 兼容旧 skills 标签
    skills: list[str] = []
    # v1 新增：可加载的 Skill 名列表
    skill_names: list[str] = []
    # v1 新增：工具名列表
    tool_names: list[str] = []

    @abstractmethod
    async def execute(self, ctx: AgentContext) -> AgentOutput:
        """执行 Agent 任务

        Args:
            ctx: 执行上下文，包含输入数据和上游产出

        Returns:
            AgentOutput 结构化输出
        """
        ...

    # ============================================================
    # v1 新增：Skill 调用（参考 crossborder）
    # ============================================================

    def _select_skill(self, intent: str) -> Optional[str]:
        """按 intent 选 Skill（Agent 内部二级路由）

        逻辑：
        1. 遍历 self.skill_names，从 skill_loader 查每个 Skill 的 metadata.intent
        2. 第一个匹配的 Skill 返回
        3. 都不匹配时返回第一个 Skill（兜底）

        Args:
            intent: 用户意图（如 "diagnosis_d2_red" / "batch_split"）

        Returns:
            skill_name（self.skill_names 中的一个）或 None
        """
        try:
            from skills.skill_loader import get_skill_loader

            loader = get_skill_loader()
            for skill_name in self.skill_names:
                skill = loader.find_by_name(skill_name)
                if skill and skill.metadata.intent == intent:
                    return skill_name
            # 兜底：返回第一个 skill
            return self.skill_names[0] if self.skill_names else None
        except Exception:
            return self.skill_names[0] if self.skill_names else None

    def _filter_tools(self, skill_name: str, all_tools: list) -> list:
        """按 Skill.allowed_tools 白名单过滤工具

        Args:
            skill_name: Skill 名
            all_tools: Agent 的全量工具列表

        Returns:
            过滤后的工具子集
        """
        try:
            from skills.skill_loader import get_skill_loader

            loader = get_skill_loader()
            return loader.filter_tools(skill_name, all_tools)
        except Exception:
            return all_tools

    async def execute_skill(
        self,
        skill_name: str,
        ctx: dict,
        *,
        tools: Optional[list] = None,
        trace_id: Optional[str] = None,
    ) -> dict:
        """执行指定 Skill（核心二级路由入口）

        工作流程：
        1. 从 skill_loader 找到 Skill 实例
        2. 按 Skill.allowed_tools 过滤 tools
        3. 调 skill.execute_with_tools(ctx, tools)
        4. Skill 失败 → 降级到 execute_with_tools（兜底）

        v1 增强（2026-07-25）：
        - 自动注入 agent_id / agent_class / trace_id 到 ctx
        - LLM 调用自动落库 audit_ai_generation

        Args:
            skill_name: Skill 名（kebab / snake / spaced 均可）
            ctx: 执行上下文（dict）
            tools: 工具列表（None 时用 self.tool_names）
            trace_id: 追踪 ID（用于 audit_ai_generation 落库）

        Returns:
            {"content": ..., "skill_name": ..., "matched": ...}
        """
        try:
            from skills.skill_loader import get_skill_loader

            loader = get_skill_loader()
            skill = loader.find_by_name(skill_name)
            if not skill:
                logger.warning(f"Skill not found: {skill_name}, fallback to None")
                return {"content": "", "skill_name": skill_name, "matched": False}

            # 过滤 tools（按 Skill 白名单）
            if tools is None:
                tools = []
            filtered_tools = self._filter_tools(skill_name, tools)

            # v1 增强：注入 agent 元数据到 ctx（供 Skill.audit 使用）
            if isinstance(ctx, dict):
                ctx = dict(ctx)  # 不修改原 ctx
                if "agent_id" not in ctx:
                    ctx["agent_id"] = self.name
                if "agent_class" not in ctx:
                    ctx["agent_class"] = self.__class__.__name__
                if not ctx.get("trace_id") and trace_id:
                    ctx["trace_id"] = trace_id
                # 注入 skill_id / skill_intent（便于审计和路由）
                if "skill_id" not in ctx:
                    ctx["skill_id"] = skill.metadata.name
                if "skill_intent" not in ctx and skill.metadata.intent:
                    ctx["skill_intent"] = skill.metadata.intent
                # v2：把过滤后的工具包成 ToolCaller 注入 ctx（供 Skill 取数）
                from tools.registry import ToolCaller

                ctx["tool_caller"] = ToolCaller(filtered_tools)

            # 执行 Skill（带 LLM 调用追踪）
            result = await skill.execute_with_tools(
                ctx,
                filtered_tools,
                trace_id=trace_id or (ctx.get("trace_id") if isinstance(ctx, dict) else None),
                agent_id=self.name,
                agent_class=self.__class__.__name__,
            )
            return result
        except Exception as e:
            logger.error(f"Skill execution failed: {skill_name}, error={e}")
            # 兜底：返回空内容
            return {"content": "", "skill_name": skill_name, "matched": False, "error": str(e)}

    # ============================================================
    # 工具方法
    # ============================================================

    @staticmethod
    def llm_available() -> bool:
        """LLM 是否可用"""
        from utils.config import settings
        return settings.llm_available

    @staticmethod
    def publish_event(event_type: str, **kwargs) -> None:
        """发布事件到事件总线"""
        try:
            from services.event_bus import publish_event
            publish_event(event_type, **kwargs)
        except Exception:
            pass  # 事件发布失败不影响主流程

    @staticmethod
    def log_audit(event_type: str, actor: str, action: str, **kwargs) -> None:
        """记录审计日志"""
        try:
            from services.audit_service import log_audit
            log_audit(event_type=event_type, actor=actor, action=action, **kwargs)
        except Exception:
            pass

    def __repr__(self) -> str:
        return f"<Agent {self.name} skill_names={self.skill_names} tools={self.tool_names}>"


# ============================================================
# LLM 辅助（可选）
# ============================================================

async def llm_complete_safe(prompt: str, system: Optional[str] = None) -> Optional[str]:
    """安全调用 LLM（不可用时返回 None）"""
    if not BaseAgent.llm_available():
        return None
    try:
        from utils.llm_client import get_llm_client
        client = get_llm_client()
        resp = await _async_complete(client, prompt, system)
        return resp.text if resp and resp.ok else None
    except Exception:
        return None


async def _async_complete(client, prompt: str, system: Optional[str]) -> Any:
    """将同步 LLM 调用包装为异步（使用线程池）"""
    import asyncio
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, lambda: client.complete(prompt, system=system))


__all__ = ["BaseAgent", "AgentContext", "AgentOutput", "llm_complete_safe"]
