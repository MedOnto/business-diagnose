"""Strategy Advisor Skill - 策略配置 AI 助手

工作流程：
1. Read - 查已有策略、可复用审批流模板
2. Reason - LLM 生成 spec JSON
3. Write - 返回草稿（不落库，让用户确认）
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional

from loguru import logger


# 5 种动作类型定义
ACTION_TYPES = {
    "EMAIL": {
        "label": "发送邮件",
        "required_fields": ["to", "subject", "body_template"],
        "example": {
            "type": "EMAIL",
            "to": "district_manager",
            "subject": "【诊断】{{subject.name}} 异常",
            "body_template": "代表 {{subject.name}} 月费用 {{value}} 元...",
        },
    },
    "SMS": {
        "label": "发送短信",
        "required_fields": ["to", "body"],
        "example": {
            "type": "SMS",
            "to": "{{subject.phone}}",
            "body": "您的月招待费异常，请登录系统查看。",
        },
    },
    "HOOK": {
        "label": "调外部接口",
        "required_fields": ["url", "method", "payload"],
        "example": {
            "type": "HOOK",
            "url": "https://erp.example.com/api/order",
            "method": "POST",
            "payload": {"subject_id": "{{subject.id}}", "action": "freeze"},
        },
    },
    "UPDATE_FIELD": {
        "label": "更新字段",
        "required_fields": ["table", "field", "value"],
        "example": {
            "type": "UPDATE_FIELD",
            "table": "subject",
            "field": "status",
            "value": "RED_FLAG",
        },
    },
    "CREATE_TASK": {
        "label": "创建任务",
        "required_fields": ["assignee_role", "action", "priority", "due_hours"],
        "example": {
            "type": "CREATE_TASK",
            "assignee_role": "REPRESENTATIVE",
            "action": "IMPROVEMENT_PLAN",
            "priority": "P0",
            "due_hours": 48,
        },
    },
}

# SLA 约定
SLA_BY_COLOR = {
    "BLACK": {"hours": 48, "label": "48 小时"},
    "RED": {"hours": 168, "label": "7 天"},
    "YELLOW": {"hours": 720, "label": "30 天"},
    "GREEN": {"hours": None, "label": "无"},
}


class StrategyAdvisorSkill:
    """策略配置 AI 助手 Skill"""

    name = "strategy_advisor"
    description = "业务诊断策略配置 AI 助手：自然语言 → 策略 + 动作序列草稿"

    def __init__(self):
        self._body: Optional[str] = None

    async def load_body(self) -> str:
        if self._body is None:
            skill_md = Path(__file__).parent / "SKILL.md"
            if skill_md.exists():
                content = skill_md.read_text(encoding="utf-8")
                m = re.search(r"^---\n.*?\n---\n(.*)", content, re.DOTALL)
                self._body = m.group(1) if m else content
            else:
                self._body = ""
        return self._body

    async def execute_with_tools(
        self,
        ctx: dict,
        tools: list,
        *,
        trace_id: str | None = None,
        agent_id: str | None = None,
        agent_class: str | None = None,
    ) -> dict:
        user_input = ctx.get("user_input", "")
        project_version_id = ctx.get("project_version_id", "")

        # 1. Read - 通过工具层取数
        tc = ctx.get("tool_caller")
        existing_strategies: list[dict] = []
        workflow_templates: list[dict] = []
        if tc is not None:
            if tc.has("query_existing_strategies"):
                r = await tc.call("query_existing_strategies", project_version_id=project_version_id)
                existing_strategies = r.data or [] if r.ok else []
            if tc.has("query_workflow_templates"):
                t = await tc.call("query_workflow_templates", project_version_id=project_version_id)
                workflow_templates = t.data or [] if t.ok else []
        suggested_template = self._suggest_template(user_input, workflow_templates)

        # 2. Reason
        from utils.llm_client import llm_chat

        body = await self.load_body()
        system_prompt = self._build_system_prompt(
            body, existing_strategies, workflow_templates, project_version_id
        )
        user_msg = self._build_user_prompt(user_input, suggested_template)

        resp = llm_chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
            agent_id=agent_id or self.name,
            skill_id=self.name,
            skill_intent="strategy_config",
            trace_id=trace_id,
        )

        # 3. Write
        llm_text = resp.text if hasattr(resp, "text") else str(resp)
        draft = self._parse_draft(llm_text)
        explanation = self._extract_explanation(llm_text)

        return {
            "skill_name": self.name,
            "draft": draft,
            "explanation": explanation,
            "existing_strategies": existing_strategies,
            "workflow_templates": workflow_templates,
            "suggested_template": suggested_template,
            "context": {
                "project_version_id": project_version_id,
                "llm_ok": getattr(resp, "ok", False),
            },
        }

    # ============================================================
    # 辅助方法
    # ============================================================

    def _query_existing_strategies(self, ctx: dict, tools: list) -> list[dict]:
        """保留兼容签名；新路径走 ctx["tool_caller"]（见 execute_with_tools）"""
        return []

    def _query_workflow_templates(self, ctx: dict, tools: list) -> list[dict]:
        """保留兼容签名；新路径走 ctx["tool_caller"]（见 execute_with_tools）"""
        return []

    def _suggest_template(self, user_input: str, templates: list) -> Optional[str]:
        """根据用户输入建议模板"""
        if not templates:
            return None
        user_lower = user_input.lower()
        # 简单匹配：找模板名包含用户输入关键词的
        for t in templates:
            name = t.get("template_name", t.get("name", ""))
            if name and any(kw in name for kw in ["D2", "招待", "费用", "红牌"]):
                if any(kw in user_lower or user_lower in str(name) for kw in ["D2", "招待", "费用"]):
                    return name
        return None

    def _build_system_prompt(
        self, body: str, existing: list, templates: list, project_version_id: str
    ) -> str:
        return f"""你是业务诊断策略配置 AI 助手。严格按照以下规范生成策略草稿。

# 角色定位
把"标红后 3 天内抄送地区经理"这种自然语言，转化为结构化策略定义。

# 5 种动作类型
{json.dumps(ACTION_TYPES, ensure_ascii=False, indent=2)}

# SLA 约定（按灯色）
{json.dumps(SLA_BY_COLOR, ensure_ascii=False, indent=2)}

# 当前项目已有策略（避免重复）
{json.dumps(existing[:10], ensure_ascii=False, indent=2, default=str)}

# 可用审批流模板（建议复用）
{json.dumps(templates[:10], ensure_ascii=False, indent=2, default=str)}

# 项目版本
{project_version_id or "（未指定）"}

# 输出格式
1. 一段自然语言说明
2. 一段 JSON 草稿（用 ```json 包裹）

# 字段
- strategy_name / description
- scope: {{"color": [...], "domain": [...]}}
- trigger: "diagnosis_color in [RED, BLACK]"
- spec: {{valid_period, target_metric, success_criteria}}
- actions: [动作对象列表，按执行顺序]
- priority: P0/P1/P2
- related_workflow_template: 模板 ID（可选）

# 重要约束
- scope.color 只能是 RED / YELLOW / BLACK / GREEN
- CREATE_TASK 必填 due_hours
- EMAIL 必填 body_template（Jinja2 风格 {{variable}}）
- 复用优先：若 templates 中有匹配，建议复用
- 草稿不落库：必须用户点"保存"才写 DB
"""

    def _build_user_prompt(self, user_input: str, suggested: Optional[str]) -> str:
        prompt = user_input
        if suggested:
            prompt += f"\n\n（建议复用审批流模板：{suggested}）"
        return prompt

    def _parse_draft(self, llm_output: str) -> dict:
        if not llm_output:
            return {}
        match = re.search(r"```json\s*\n(.*?)\n```", llm_output, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass
        match = re.search(r"```\s*\n(.*?)\n```", llm_output, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass
        match = re.search(r"\{[\s\S]*\}", llm_output)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
        return {}

    def _extract_explanation(self, llm_output: str) -> str:
        if not llm_output:
            return ""
        text = re.sub(r"```json\s*\n.*?\n```", "", llm_output, flags=re.DOTALL)
        text = re.sub(r"```\s*\n.*?\n```", "", text, flags=re.DOTALL)
        return text.strip()


async def run(ctx: dict) -> dict:
    skill = StrategyAdvisorSkill()
    return await skill.execute_with_tools(ctx, [])


__all__ = ["StrategyAdvisorSkill", "run", "ACTION_TYPES", "SLA_BY_COLOR"]
