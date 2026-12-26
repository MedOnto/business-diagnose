"""Case Explainer Skill - 诊断信号 AI 解释助手

工作流程：
1. Read - 查 case + 证据 + 相似 case + 主体历史
2. Reason - LLM 写解释
3. Write - 写入 case.comment + 返回前端
"""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any, Optional

from loguru import logger


class CaseExplainerSkill:
    """诊断信号 AI 解释助手 Skill"""

    name = "case_explainer"
    description = "业务诊断案例 AI 解释助手：为什么 + 怎么办"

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
        case_id = ctx.get("case_id", "")

        # 1. Read - 通过工具层取数（修正：原代码查 case_evidence/case_comment/metric_value 等不存在的表/列）
        tc = ctx.get("tool_caller")
        case: dict = {}
        evidence: dict = {"rules": []}
        related: list[dict] = []
        subject_history: list[dict] = []
        if tc is not None:
            c = await tc.call("query_case", case_id=case_id)
            case = c.data or {} if c.ok else {}
            e = await tc.call("query_case_evidence", case_id=case_id)
            evidence = e.data or {"rules": []} if e.ok else {"rules": []}
            subject_id = case.get("subject_id", "")
            if subject_id:
                rc = await tc.call("query_related_cases", subject_id=subject_id, limit=5)
                related = rc.data or [] if rc.ok else []
                sh = await tc.call("query_subject_history", subject_id=subject_id, periods=6)
                subject_history = sh.data or [] if sh.ok else []
        else:
            case = self._query_case(ctx, case_id)
            evidence = self._query_evidence(ctx, case_id)
            related = self._query_related_cases(ctx, case)
            subject_history = self._query_subject_history(ctx, case)

        # 2. Reason
        from utils.llm_client import llm_chat

        body = await self.load_body()
        system_prompt = self._build_system_prompt(body, case)
        user_msg = self._build_user_prompt(case, evidence, related, subject_history)

        resp = llm_chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
            agent_id=agent_id or self.name,
            skill_id=self.name,
            skill_intent="case_explain",
            trace_id=trace_id,
        )

        explanation = resp.text if hasattr(resp, "text") else str(resp)
        root_causes = self._extract_section(explanation, "可能的根因")
        suggestions = self._extract_section(explanation, "建议")

        # 3. Write - 写入 case.comment（经工具层）
        comment_id = ""
        if tc is not None and tc.has("write_case_comment"):
            wc = await tc.call("write_case_comment", case_id=case_id, content=explanation, trace_id=trace_id)
            comment_id = (wc.data or {}).get("comment_id", "") if wc else ""
        else:
            comment_id = self._write_case_comment(case_id, explanation, trace_id)

        return {
            "skill_name": self.name,
            "explanation": explanation,
            "case_id": case_id,
            "root_causes": root_causes,
            "suggestions": suggestions,
            "comment_id": comment_id,
            "context": {
                "case_id": case_id,
                "color": case.get("color", "?"),
                "subject_id": case.get("subject_id", "?"),
                "llm_ok": getattr(resp, "ok", False),
            },
        }

    # ============================================================
    # 辅助方法
    # ============================================================

    def _query_case(self, ctx: dict, case_id: str) -> dict:
        try:
            from models.database import db_conn
            with db_conn() as conn:
                cur = conn.execute("SELECT * FROM diagnostic_case WHERE id = %s", (case_id,))
                row = cur.fetchone()
                return dict(row) if row else {"case_id": case_id, "color": "RED"}
        except Exception as e:
            logger.debug(f"查询 case 失败: {e}")
            return {"case_id": case_id, "color": "RED"}

    def _query_evidence(self, ctx: dict, case_id: str) -> dict:
        try:
            from models.database import db_conn

            with db_conn() as conn:
                row = conn.execute(
                    "SELECT run_id FROM diagnostic_case WHERE id = ?", (case_id,)
                ).fetchone()
                if not row:
                    return {"rules": []}
                run_id = row.get("run_id") if isinstance(row, dict) else row[0]
                cur = conn.execute(
                    """SELECT re.id, re.subject_id, re.outputs, re.evidence,
                              rv.dsl, rv.ruleset_id
                       FROM rule_execution re
                       LEFT JOIN rule_version rv ON rv.id = re.rule_version_id
                       WHERE re.run_id = ? LIMIT 20""",
                    (run_id,),
                )
                rows = [dict(r) for r in cur.fetchall()]
                return {"rules": rows}
        except Exception as e:
            logger.debug(f"查询证据失败: {e}")
            return {"rules": []}

    def _query_related_cases(self, ctx: dict, case: dict) -> list[dict]:
        try:
            from models.database import db_conn

            subject_id = case.get("subject_id", "")
            if not subject_id:
                return []
            with db_conn() as conn:
                cur = conn.execute(
                    """SELECT c.id, c.overall_color AS color, c.classification, r.period
                       FROM diagnostic_case c
                       LEFT JOIN diagnostic_run r ON r.id = c.run_id
                       WHERE c.subject_id = ? ORDER BY c.created_at DESC LIMIT 5""",
                    (subject_id,),
                )
                return [dict(r) for r in cur.fetchall()]
        except Exception as e:
            logger.debug(f"查询相关 case 失败: {e}")
            return []

    def _query_subject_history(self, ctx: dict, case: dict) -> list[dict]:
        try:
            from models.database import db_conn

            subject_id = case.get("subject_id", "")
            if not subject_id:
                return []
            with db_conn() as conn:
                cur = conn.execute(
                    """SELECT period, metric_id, value, formula_version
                       FROM metric_snapshot WHERE subject_id = ?
                       ORDER BY period DESC LIMIT 6""",
                    (subject_id,),
                )
                return [dict(r) for r in cur.fetchall()]
        except Exception as e:
            logger.debug(f"查询主体历史失败: {e}")
            return []

    def _extract_section(self, text: str, section_name: str) -> list[str]:
        """从 Markdown 文本提取指定章节的列表项"""
        if not text or section_name not in text:
            return []
        idx = text.find(f"## {section_name}")
        if idx < 0:
            return []
        # 找到下一个 ## 之前
        tail = text[idx:]
        next_section = re.search(r"\n##\s", tail[len(f"## {section_name}"):])
        if next_section:
            tail = tail[: next_section.start() + len(f"## {section_name}")]
        # 提取 1. 2. 3. 开头的行
        items = []
        for line in tail.split("\n"):
            line = line.strip()
            if re.match(r"^\d+\.\s", line):
                items.append(line)
        return items

    def _write_case_comment(
        self, case_id: str, explanation: str, trace_id: Optional[str]
    ) -> str:
        """写入 case.comment 表"""
        comment_id = f"comment_ai_{uuid.uuid4().hex[:12]}"
        try:
            from datetime import datetime
            from models.database import db_conn
            with db_conn() as conn:
                conn.execute(
                    """INSERT INTO case_comment
                       (id, case_id, content, comment_type, author_type, trace_id, created_at)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                    (
                        comment_id,
                        case_id,
                        explanation,
                        "AI_EXPLANATION",
                        "system-ai",
                        trace_id or "",
                        datetime.utcnow().isoformat(),
                    ),
                )
            logger.info(f"Case comment 写入成功: {comment_id}")
            return comment_id
        except Exception as e:
            logger.debug(f"Case comment 写入失败（不阻塞主流程）: {e}")
            return comment_id

    def _build_system_prompt(self, body: str, case: dict) -> str:
        subject_type = case.get("subject_type", "REPRESENTATIVE")
        type_map = {
            "REPRESENTATIVE": "代表本人",
            "DISTRICT_MGR": "地区经理",
            "REGION_MGR": "区域经理",
            "BIG_REGION_MGR": "大区经理",
        }
        audience = type_map.get(subject_type, "代表本人")
        return f"""你是业务诊断案例 AI 解释助手。对象：{audience}。

# 3 段式输出要求
1. **信号解读**：这个 case 触发了什么规则，超过什么阈值
2. **可能的根因（2-3 条）**：基于证据的根因 + 历史的根因 + 需核实的根因
3. **建议（2-3 条）**：具体动作 + 参考话术

# 写作风格
- 用"我理解"而非"你应该"
- 避免"违规 / 严重 / 警告"这种审判词
- 建议要具体（不要"加强管理"）
- 话术要温和（"可以..."、"建议你..."）
- 控制在 200-400 字

# 重要约束
- 不带审判语气
- 建议要具体可执行
- 不编造证据（所有数据必须从 case 元数据 + 证据 + 历史来）
- 最后加一句"AI 解释仅供参考，最终结论以人工审核为准"

# 输出格式
Markdown 文本
"""

    def _build_user_prompt(
        self, case: dict, evidence: dict, related: list, history: list
    ) -> str:
        return f"""# Case 元数据
{json.dumps(case, ensure_ascii=False, indent=2, default=str)}

# 证据（命中的规则 + 阈值 + 历史对比）
{json.dumps(evidence, ensure_ascii=False, indent=2, default=str)}

# 同主体历史 case
{json.dumps(related, ensure_ascii=False, indent=2, default=str)}

# 主体 6 期历史
{json.dumps(history, ensure_ascii=False, indent=2, default=str)}

请按 3 段式输出 AI 解释（200-400 字）。
"""


async def run(ctx: dict) -> dict:
    skill = CaseExplainerSkill()
    return await skill.execute_with_tools(ctx, [])


__all__ = ["CaseExplainerSkill", "run"]
