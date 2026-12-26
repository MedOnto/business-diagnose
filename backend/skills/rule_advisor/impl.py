"""Rule Advisor Skill - 规则生成 AI 助手

工作流程：
1. Read - 查已有规则、可用指标、DSL 范例
2. Reason - LLM 生成 YAML DSL
3. Write - 返回草稿（不落库，让用户确认）
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional

import yaml
from loguru import logger


# 4 色灯枚举
COLOR_TAXONOMY = {
    "GREEN": {"label": "🟢 正常", "sla": None, "priority": "P3"},
    "YELLOW": {"label": "🟡 关注", "sla": None, "priority": "P2"},
    "RED": {"label": "🔴 异常", "sla": "7 天", "priority": "P0/P1"},
    "BLACK": {"label": "⚫ 严重", "sla": "48 小时", "priority": "P0"},
}

# DSL 范例（用于 prompt 参考）
DSL_EXAMPLES = [
    {
        "rule_name": "D2 月费超 12000 红牌",
        "color": "RED",
        "priority": "P0",
        "condition": "metric.d2_monthly_fee > 12000",
        "scope_filter": {"big_region": ["华南"], "subject_level": "REPRESENTATIVE"},
        "description": "代表月招待费 > 12000 元 → 标红",
    },
    {
        "rule_name": "D2 连续 3 月增长率 > 20% 红牌",
        "color": "RED",
        "priority": "P1",
        "condition": "rolling(3).max(metric.d2_growth_rate) > 0.2",
        "scope_filter": {"subject_level": "REPRESENTATIVE"},
        "description": "连续 3 个月增长率 > 20% → 标红",
    },
    {
        "rule_name": "D2 月费 8000-12000 黄牌",
        "color": "YELLOW",
        "priority": "P2",
        "condition": "metric.d2_monthly_fee > 8000 and metric.d2_monthly_fee <= 12000",
        "description": "月费在 8000-12000 区间 → 标黄",
    },
]


class RuleAdvisorSkill:
    """规则生成 AI 助手 Skill"""

    name = "rule_advisor"
    description = "业务诊断规则生成 AI 助手：自然语言 → YAML DSL 草稿"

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
        existing_rules: list[dict] = []
        available_metrics: list[dict] = []
        if tc is not None:
            if tc.has("query_existing_rules"):
                r = await tc.call("query_existing_rules", project_version_id=project_version_id)
                existing_rules = r.data or [] if r.ok else []
            if tc.has("query_metric_list"):
                m = await tc.call("query_metric_list", project_version_id=project_version_id)
                available_metrics = m.data or [] if m.ok else []

        # 冲突检测
        conflicts = self._detect_conflicts(user_input, existing_rules, available_metrics)

        # 2. Reason
        from utils.llm_client import llm_chat

        body = await self.load_body()
        system_prompt = self._build_system_prompt(body, existing_rules, available_metrics, project_version_id)
        user_msg = self._build_user_prompt(user_input, conflicts)

        resp = llm_chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
            agent_id=agent_id or self.name,
            skill_id=self.name,
            skill_intent="rule_config",
            trace_id=trace_id,
        )

        # 3. Write
        llm_text = resp.text if hasattr(resp, "text") else str(resp)
        yaml_text = self._extract_yaml(llm_text)
        rules = self._parse_yaml(yaml_text)
        explanation = self._extract_explanation(llm_text)

        return {
            "skill_name": self.name,
            "draft": {"rules": rules},
            "explanation": explanation,
            "yaml_text": yaml_text,
            "existing_rules": existing_rules,
            "available_metrics": available_metrics,
            "conflicts": conflicts,
            "context": {
                "project_version_id": project_version_id,
                "llm_ok": getattr(resp, "ok", False),
            },
        }

    # ============================================================
    # 辅助方法
    # ============================================================

    def _query_existing_rules(self, ctx: dict, tools: list) -> list[dict]:
        """保留兼容签名；新路径走 ctx["tool_caller"]（见 execute_with_tools）"""
        return []

    def _query_metrics(self, ctx: dict, tools: list) -> list[dict]:
        """保留兼容签名；新路径走 ctx["tool_caller"]（见 execute_with_tools）"""
        return []

    def _detect_conflicts(self, user_input: str, existing: list, metrics: list) -> list[dict]:
        """检测规则冲突（简单实现：阈值对比）"""
        conflicts = []
        if not existing:
            return conflicts
        # 提取用户输入中的数字（潜在阈值）
        user_numbers = re.findall(r"\d+(?:\.\d+)?", user_input)
        for r in existing:
            r_cond = r.get("condition", "") if isinstance(r, dict) else ""
            r_numbers = re.findall(r"\d+(?:\.\d+)?", r_cond)
            overlap = set(user_numbers) & set(r_numbers)
            if overlap:
                conflicts.append({
                    "type": "threshold_overlap",
                    "existing_rule": r.get("rule_name", r.get("name", "?")),
                    "overlap_values": list(overlap),
                    "suggestion": "请检查阈值是否冲突",
                })
        return conflicts

    def _build_system_prompt(self, body: str, existing: list, metrics: list, project_version_id: str) -> str:
        return f"""你是业务诊断规则生成 AI 助手。严格按照以下规范生成 YAML DSL 规则。

# 角色定位
把"超过 12000 一律红"这种自然语言，转化为业务诊断平台可执行的规则。

# 4 色灯体系
{json.dumps(COLOR_TAXONOMY, ensure_ascii=False, indent=2)}

# DSL 规范（simpleeval）
- metric.<name>：指标值
- subject.<field>：主体属性（big_region / region / subject_level / subject_type / age / tenure）
- context.<field>：上下文
- 操作符：> < >= <= == != and or not
- 时间窗口：rolling(N).<func>(metric.<name>)

# DSL 范例
{json.dumps(DSL_EXAMPLES, ensure_ascii=False, indent=2)}

# 当前项目已有规则（避免重复/冲突）
{json.dumps(existing[:10], ensure_ascii=False, indent=2, default=str)}

# 可用指标
{json.dumps(metrics[:10], ensure_ascii=False, indent=2, default=str)}

# 项目版本
{project_version_id or "（未指定）"}

# 输出格式
1. 一段自然语言说明（"我理解您想...，已为您生成...，注意..."）
2. 一段 YAML 格式规则列表（用 ```yaml 包裹）

# 重要约束
- condition 必须是 simpleeval 可执行表达式（禁止 import / eval）
- scope_filter 用 JSON 对象
- DSL 变量用 snake_case
- color 只能从 GREEN / YELLOW / RED / BLACK 选
- 复用优先：若已有相似规则，在说明中明确告知
"""

    def _build_user_prompt(self, user_input: str, conflicts: list) -> str:
        prompt = user_input
        if conflicts:
            prompt += "\n\n（检测到以下潜在冲突，请考虑：\n"
            for c in conflicts:
                prompt += f"- {c['type']}: 与 [{c['existing_rule']}] 阈值 {c['overlap_values']} 重叠\n"
            prompt += "）"
        return prompt

    def _extract_yaml(self, llm_output: str) -> str:
        """提取 ```yaml ... ``` 块"""
        if not llm_output:
            return ""
        match = re.search(r"```yaml\s*\n(.*?)\n```", llm_output, re.DOTALL)
        if match:
            return match.group(1)
        # 尝试 ``` 通用块
        match = re.search(r"```\s*\n(.*?)\n```", llm_output, re.DOTALL)
        if match:
            return match.group(1)
        return ""

    def _parse_yaml(self, yaml_text: str) -> list[dict]:
        """解析 YAML 为规则列表"""
        if not yaml_text:
            return []
        try:
            parsed = yaml.safe_load(yaml_text)
            if isinstance(parsed, list):
                return parsed
            if isinstance(parsed, dict):
                return [parsed]
            return []
        except yaml.YAMLError as e:
            logger.warning(f"YAML 解析失败: {e}")
            return []

    def _extract_explanation(self, llm_output: str) -> str:
        if not llm_output:
            return ""
        text = re.sub(r"```yaml\s*\n.*?\n```", "", llm_output, flags=re.DOTALL)
        text = re.sub(r"```\s*\n.*?\n```", "", text, flags=re.DOTALL)
        return text.strip()


async def run(ctx: dict) -> dict:
    skill = RuleAdvisorSkill()
    return await skill.execute_with_tools(ctx, [])


__all__ = ["RuleAdvisorSkill", "run", "COLOR_TAXONOMY", "DSL_EXAMPLES"]
