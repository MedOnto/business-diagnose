"""Metric Advisor Skill - 指标配置 AI 助手

工作流程：
1. Read - 查已有指标、12 域枚举、主体分类
2. Reason - LLM 生成草稿 JSON
3. Write - 返回草稿（不落库，让用户确认）
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional

from loguru import logger


# ============================================================
# 12 域枚举（与 SKILL.md 保持一致）
# ============================================================

DOMAIN_TAXONOMY = {
    "D1_INCOME": "D1 收入健康度",
    "D2_FEE": "D2 费用健康度",
    "D3_RESOURCE": "D3 资源效能",
    "D4_BEHAVIOR": "D4 业务行为",
    "D5_DEV": "D5 客户开发",
    "D6_MGMT": "D6 客户管理",
    "D7_ACCESS": "D7 准入管理",
    "D8_MARKET": "D8 市场环境",
    "D9_CAPABILITY": "D9 能力建设",
    "D10_COLLAB": "D10 管理协同",
    "D11_COMPLIANCE": "D11 合规边界",
    "D12_STRATEGY": "D12 战略对齐",
}

# 大区枚举
BIG_REGIONS = ["华南", "华东", "华北", "西南", "华中", "东北", "西北"]

# 主体层级枚举
SUBJECT_LEVELS = [
    "REPRESENTATIVE", "DISTRICT_MGR", "REGION_MGR",
    "BIG_REGION_MGR", "DEPARTMENT", "HOSPITAL",
]

# 数据源枚举（mock）
DATA_SOURCES = {
    "fin_c2": "财务费用明细（含招待费）",
    "cloud_revenue": "云端销售数据",
    "hr_attendance": "HR 考勤数据",
    "collab_log": "协同工作日志",
    "crm_visit": "CRM 拜访记录",
}

# 阈值约定（业务场景 → 黄/红/黑）
THRESHOLD_CONVENTIONS = {
    "fee_over_budget": {"yellow": 0.8, "red": 1.2, "black": 1.5},
    "revenue_attainment": {"yellow": 0.9, "red": 0.7, "black": 0.5},
    "growth_decline": {"yellow": -0.1, "red": -0.25, "black": -0.4},
    "growth_explosive": {"yellow": 0.5, "red": 1.0, "black": 2.0},
    "count_attainment": {"yellow": 0.8, "red": 0.6, "black": 0.4},
}


class MetricAdvisorSkill:
    """指标配置 AI 助手 Skill"""

    name = "metric_advisor"
    description = "业务诊断指标配置 AI 助手：自然语言 → 指标定义草稿"

    def __init__(self):
        self._body: Optional[str] = None

    async def load_body(self) -> str:
        """懒加载 SKILL.md body"""
        if self._body is None:
            skill_md = Path(__file__).parent / "SKILL.md"
            if skill_md.exists():
                content = skill_md.read_text(encoding="utf-8")
                # 去掉 frontmatter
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
        """执行 Skill

        Args:
            ctx: 必含 user_input / project_version_id / agent_id / agent_class / trace_id
            tools: 工具列表（可空，使用 mock fallback）
        """
        user_input = ctx.get("user_input", "")
        project_version_id = ctx.get("project_version_id", "")

        # 1. Read - 通过工具层查已有指标（修正：原 services.metric_service.list_metrics 不存在）
        tc = ctx.get("tool_caller")
        existing_metrics: list[dict] = []
        if tc is not None and tc.has("query_metric_list"):
            res = await tc.call("query_metric_list", project_version_id=project_version_id)
            if res.ok:
                existing_metrics = res.data or []
        similar_metrics = self._find_similar(user_input, existing_metrics)

        # 2. Reason - 调 LLM 生成草稿
        from utils.llm_client import llm_chat

        body = await self.load_body()
        system_prompt = self._build_system_prompt(body, existing_metrics, project_version_id)
        user_msg = self._build_user_prompt(user_input, similar_metrics)

        resp = llm_chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
            agent_id=agent_id or self.name,
            skill_id=self.name,
            skill_intent="metric_config",
            trace_id=trace_id,
        )

        # 3. Write - 解析 LLM 输出为结构化草稿
        draft = self._parse_draft(resp.text if hasattr(resp, "text") else str(resp))
        explanation = self._extract_explanation(resp.text if hasattr(resp, "text") else "")

        return {
            "skill_name": self.name,
            "draft": draft,
            "explanation": explanation,
            "existing_metrics": existing_metrics,
            "similar_metrics": similar_metrics,
            "context": {
                "project_version_id": project_version_id,
                "llm_ok": getattr(resp, "ok", False),
                "llm_error": getattr(resp, "error", None),
            },
        }

    # ============================================================
    # 辅助方法
    # ============================================================

    def _find_similar(self, user_input: str, existing: list[dict]) -> list[dict]:
        """找相似指标（关键词匹配）"""
        if not existing:
            return []
        user_keywords = set(re.findall(r"[\u4e00-\u9fa5]+", user_input))
        similar = []
        for m in existing:
            name = m.get("metric_name", "") or m.get("name", "")
            if not name:
                continue
            name_keywords = set(re.findall(r"[\u4e00-\u9fa5]+", name))
            overlap = user_keywords & name_keywords
            if overlap and len(overlap) >= 1:
                similar.append({
                    **m,
                    "_overlap_keywords": list(overlap),
                })
        return similar[:3]

    def _build_system_prompt(self, body: str, existing: list, project_version_id: str) -> str:
        return f"""你是业务诊断平台的指标配置 AI 助手。严格按照以下规范生成指标草稿。

# 角色定位
帮助运营中心/各中心高级经理把"我要监控 X"这种自然语言需求，转化为规范的指标定义草稿。

# 12 域分类（结果圈 / 直接驱动 / 间接驱动 / 约束圈）
{json.dumps(DOMAIN_TAXONOMY, ensure_ascii=False, indent=2)}

# 大区枚举
{BIG_REGIONS}

# 主体层级枚举
{SUBJECT_LEVELS}

# 数据源枚举
{json.dumps(DATA_SOURCES, ensure_ascii=False, indent=2)}

# 阈值约定（业务场景 → 黄/红/黑）
{json.dumps(THRESHOLD_CONVENTIONS, ensure_ascii=False, indent=2)}

# 当前项目已有指标
{json.dumps(existing[:10], ensure_ascii=False, indent=2)}

# 项目版本
{project_version_id or "（未指定）"}

# 输出格式
请输出两段：
1. 一段自然语言解释（"我理解您想监控...，已为您生成..."）
2. 一段 JSON 草稿（用 ```json 包裹），字段：metric_name / domain / formula / unit / data_source / aggregation / time_window / yellow_threshold / red_threshold / black_threshold / scope_filter / description / related_diagnosis_project

# 重要约束
- formula 必须用 DSL 字符串（变量用 snake_case）
- domain 必须从 12 域枚举中选
- scope_filter.big_region 必须从大区枚举中选（数组）
- scope_filter.subject_level 必须从主体层级枚举中选
- 复用优先：若已有相似指标，在解释中明确告知
"""

    def _build_user_prompt(self, user_input: str, similar: list) -> str:
        prompt = user_input
        if similar:
            prompt += "\n\n（注：当前项目已存在以下相似指标，请考虑复用：\n"
            for s in similar:
                prompt += f"- {s.get('metric_name', s.get('name', '?'))}\n"
            prompt += "）"
        return prompt

    def _parse_draft(self, llm_output: str) -> dict:
        """从 LLM 输出提取 JSON 草稿"""
        if not llm_output:
            return {}
        # 尝试匹配 ```json ... ``` 块
        match = re.search(r"```json\s*\n(.*?)\n```", llm_output, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError as e:
                logger.warning(f"JSON 解析失败: {e}")
        # 尝试匹配 ``` ... ``` 块
        match = re.search(r"```\s*\n(.*?)\n```", llm_output, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass
        # 尝试直接找 { ... } 块
        match = re.search(r"\{[\s\S]*\}", llm_output)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
        return {}

    def _extract_explanation(self, llm_output: str) -> str:
        """提取 LLM 输出的自然语言解释（去掉 JSON 部分）"""
        if not llm_output:
            return ""
        # 去掉 ```json ... ``` 块
        text = re.sub(r"```json\s*\n.*?\n```", "", llm_output, flags=re.DOTALL)
        # 去掉 ``` ... ``` 块
        text = re.sub(r"```\s*\n.*?\n```", "", text, flags=re.DOTALL)
        return text.strip()


# 顶层 run() 函数（兼容 SkillLoader 导入）
async def run(ctx: dict) -> dict:
    """Skill 入口（兼容函数式调用）"""
    skill = MetricAdvisorSkill()
    return await skill.execute_with_tools(ctx, [])


__all__ = ["MetricAdvisorSkill", "run", "DOMAIN_TAXONOMY", "BIG_REGIONS", "DATA_SOURCES"]
