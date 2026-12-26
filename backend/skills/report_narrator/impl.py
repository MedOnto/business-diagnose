"""Report Narrator Skill - 报告 AI 解读生成器

工作流程：
1. Read - 查 Run 元数据、信号、指标快照、历史对比
2. Reason - 算健康度 + LLM 写解读
3. Write - 返回 narrative 文本
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional

from loguru import logger


# 健康度评分阈值
HEALTH_LEVELS = [
    (90, "健康", "各项指标稳定，无重大异常"),
    (75, "良好", "有少量关注点，整体可控"),
    (60, "警告", "有 P1 异常，需关注"),
    (40, "危险", "有 P0 红/黑信号，需立即处理"),
    (0, "严重", "多项 P0 黑信号，需紧急介入"),
]


def calc_health_score(black: int, red: int, yellow: int) -> tuple[int, str, str]:
    """计算健康度评分

    Returns:
        (score, level, description)
    """
    score = 100 - black * 15 - red * 5 - (yellow // 3) * 3
    score = max(0, score)
    for threshold, level, desc in HEALTH_LEVELS:
        if score >= threshold:
            return score, level, desc
    return score, "严重", "多项 P0 黑信号，需紧急介入"


class ReportNarratorSkill:
    """报告 AI 解读生成器 Skill"""

    name = "report_narrator"
    description = "业务诊断报告 AI 解读生成器：数据 → 业务表述"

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
        run_id = ctx.get("run_id", "")
        period = ctx.get("period", "")

        # 1. Read - 通过工具层取数
        tc = ctx.get("tool_caller")
        run_meta: dict = {}
        signals: list[dict] = []
        snapshots: list[dict] = []
        summary: dict = {"BLACK": 0, "RED": 0, "YELLOW": 0, "GREEN": 0}
        if tc is not None:
            if tc.has("query_diagnostic_run"):
                r = await tc.call("query_diagnostic_run", run_id=run_id)
                run_meta = r.data or {} if r.ok else {}
            if tc.has("query_signals_by_run"):
                s = await tc.call("query_signals_by_run", run_id=run_id, limit=50)
                signals = s.data or [] if s.ok else []
            if tc.has("query_metric_snapshots"):
                ms = await tc.call("query_metric_snapshots", run_id=run_id, limit=50)
                snapshots = ms.data or [] if ms.ok else []
            if tc.has("query_signals_summary"):
                sm = await tc.call("query_signals_summary", run_id=run_id)
                summary = sm.data or summary if sm.ok else summary
        else:
            # 无工具时的兜底（保持原逻辑）
            run_meta = self._query_run_meta(ctx, run_id)
            signals = self._query_signals(ctx, run_id)
            snapshots = self._query_snapshots(ctx, run_id)
            summary = self._signals_summary(signals)
        historical = self._query_historical(ctx)

        # 2. Reason (算健康度)
        health_score, health_level, health_desc = calc_health_score(
            summary.get("BLACK", 0),
            summary.get("RED", 0),
            summary.get("YELLOW", 0),
        )

        # 3. LLM 写解读
        from utils.llm_client import llm_chat

        body = await self.load_body()
        system_prompt = self._build_system_prompt(body, summary, health_score, health_level, health_desc)
        user_msg = self._build_user_prompt(run_meta, signals, snapshots, historical, period)

        resp = llm_chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
            agent_id=agent_id or self.name,
            skill_id=self.name,
            skill_intent="report_narrate",
            trace_id=trace_id,
        )

        narrative = resp.text if hasattr(resp, "text") else str(resp)
        top_findings = self._extract_top_findings(signals)
        suggestions = self._extract_suggestions(narrative)

        return {
            "skill_name": self.name,
            "narrative": narrative,
            "health_score": health_score,
            "health_level": health_level,
            "health_description": health_desc,
            "top_findings": top_findings,
            "suggestions": suggestions,
            "summary": summary,
            "context": {
                "run_id": run_id,
                "period": period,
                "llm_ok": getattr(resp, "ok", False),
            },
        }

    # ============================================================
    # 辅助方法
    # ============================================================

    def _query_run_meta(self, ctx: dict, run_id: str) -> dict:
        try:
            from models.database import db_conn
            with db_conn() as conn:
                cur = conn.execute("SELECT * FROM diagnostic_run WHERE id = %s", (run_id,))
                row = cur.fetchone()
                return dict(row) if row else {}
        except Exception as e:
            logger.debug(f"查询 Run meta 失败: {e}")
            return {"run_id": run_id, "period": ctx.get("period", "")}

    def _query_signals(self, ctx: dict, run_id: str) -> list[dict]:
        try:
            from models.database import db_conn
            with db_conn() as conn:
                cur = conn.execute(
                    "SELECT * FROM diagnostic_signal WHERE run_id = %s ORDER BY value DESC LIMIT 50",
                    (run_id,),
                )
                return [dict(r) for r in cur.fetchall()]
        except Exception as e:
            logger.debug(f"查询信号失败: {e}")
            return []

    def _query_snapshots(self, ctx: dict, run_id: str) -> list[dict]:
        try:
            from models.database import db_conn
            with db_conn() as conn:
                cur = conn.execute(
                    "SELECT * FROM metric_snapshot WHERE run_id = %s LIMIT 50",
                    (run_id,),
                )
                return [dict(r) for r in cur.fetchall()]
        except Exception as e:
            logger.debug(f"查询指标快照失败: {e}")
            return []

    def _signals_summary(self, signals: list) -> dict[str, int]:
        """按灯色统计"""
        summary: dict[str, int] = {"BLACK": 0, "RED": 0, "YELLOW": 0, "GREEN": 0}
        for s in signals:
            color = s.get("color", "GREEN")
            summary[color] = summary.get(color, 0) + 1
        return summary

    def _query_historical(self, ctx: dict) -> list[dict]:
        try:
            from models.database import db_conn
            with db_conn() as conn:
                cur = conn.execute(
                    """SELECT r.id, r.period, COUNT(s.id) as signal_count,
                              SUM(CASE WHEN s.color='BLACK' THEN 1 ELSE 0 END) as black_count,
                              SUM(CASE WHEN s.color='RED' THEN 1 ELSE 0 END) as red_count
                       FROM diagnostic_run r
                       LEFT JOIN diagnostic_signal s ON s.run_id = r.id
                       WHERE r.project_version_id = %s
                       GROUP BY r.id, r.period
                       ORDER BY r.period DESC LIMIT 3""",
                    (ctx.get("project_version_id", ""),),
                )
                return [dict(r) for r in cur.fetchall()]
        except Exception as e:
            logger.debug(f"查询历史失败: {e}")
            return []

    def _extract_top_findings(self, signals: list) -> list[dict]:
        """提取 TOP 3 异常（按金额降序）"""
        sorted_signals = sorted(
            signals,
            key=lambda s: s.get("value", 0) or 0,
            reverse=True,
        )
        return sorted_signals[:3]

    def _extract_suggestions(self, narrative: str) -> list[str]:
        """从 narrative 中提取建议"""
        suggestions = []
        if "建议" in narrative:
            # 简单切分：取 "## 建议" 之后到结尾
            idx = narrative.find("## 建议")
            if idx >= 0:
                tail = narrative[idx:]
                # 按行切分，找 "1. / 2. / 3." 开头的行
                for line in tail.split("\n"):
                    line = line.strip()
                    if re.match(r"^\d+\.\s*\[?P\d", line):
                        suggestions.append(line)
        return suggestions

    def _build_system_prompt(
        self, body: str, summary: dict, score: int, level: str, desc: str
    ) -> str:
        return f"""你是业务诊断报告 AI 解读生成器。报告对象：运营中心/各中心高级经理。

# 4 段式输出要求
1. **本期健康度**：1-2 句整体评价（避免数字堆砌）
2. **关键发现 TOP 3**：具体到代表姓名/地区/金额，避免"指标 A 超阈值"
3. **环比 / 同比**：改善/恶化百分比 + 结构性变化
4. **建议 3-5 条**：每条 P0/P1/P2 优先级 + 具体动作 + 责任人 + 时间节点

# 健康度评分
{score} / 100 分 - {level}
{desc}

# 当前信号统计
- 🟡 YELLOW: {summary.get('YELLOW', 0)} 个
- 🔴 RED: {summary.get('RED', 0)} 个
- ⚫ BLACK: {summary.get('BLACK', 0)} 个
- 🟢 GREEN: {summary.get('GREEN', 0)} 个

# 写作风格
- 用"我们"而非"该系统"
- 避免"指标 A 超过阈值"这种干瘪表达
- 用"代表 XX 月招待费 X 万元"代替抽象数字
- 关键数字加粗（**xxx**）
- 控制在 200-500 字

# 输出格式
Markdown 文本，直接返回。不要 JSON 包装。

# 重要约束
- 所有数字必须从输入数据中来，**不要编造**
- 建议要可执行，避免"加强管理"这种空话
- 关键发现要具体到人 / 地区 / 金额
"""

    def _build_user_prompt(
        self, run_meta: dict, signals: list, snapshots: list, historical: list, period: str
    ) -> str:
        return f"""# 当前诊断 Run
{json.dumps(run_meta, ensure_ascii=False, indent=2, default=str)}

# 周期
{period}

# 指标快照（共 {len(snapshots)} 条）
{json.dumps(snapshots[:10], ensure_ascii=False, indent=2, default=str)}

# 信号列表（共 {len(signals)} 条）
{json.dumps(signals[:20], ensure_ascii=False, indent=2, default=str)}

# 历史 3 期对比
{json.dumps(historical, ensure_ascii=False, indent=2, default=str)}

请按 4 段式输出本期诊断报告的业务解读（200-500 字）。
"""


async def run(ctx: dict) -> dict:
    skill = ReportNarratorSkill()
    return await skill.execute_with_tools(ctx, [])


__all__ = ["ReportNarratorSkill", "run", "calc_health_score", "HEALTH_LEVELS"]
