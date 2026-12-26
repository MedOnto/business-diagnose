"""诊断编排入口（v2 架构）

v2 架构（2026-07-25）：
- 单 Agent（DiagnosticSystemAgent）仅承担 AI 顾问能力。
- 诊断"编排"由 `services.diagnosis_orchestrator`（确定性流水线控制器）负责，
  不再经 LangGraph 或 AI Agent。

保留本文件作为 `run_diagnostic` 的向后兼容入口（签名不变，供 api/runs.py 调用）。
"""
from __future__ import annotations

import asyncio
from typing import Any, Optional, TypedDict

from loguru import logger

from agents.base import AgentContext, AgentOutput


# ============================================================
# 诊断图状态（兼容 v1 旧签名）
# ============================================================

class DiagnosticState(TypedDict, total=False):
    """LangGraph 诊断图共享状态（v2 兼容）"""
    run_id: str
    project_version_id: str
    period: str
    scope: dict[str, Any]
    org_snapshot_id: Optional[str]
    trace_id: Optional[str]
    user_id: Optional[str]
    inputs: dict[str, Any]
    outputs: dict[str, dict[str, Any]]
    errors: list[str]
    gate_passed: Optional[bool]
    finished: bool


# ============================================================
# 构建诊断图（v2 已废弃，仅返回 None 兼容）
# ============================================================

def build_diagnostic_graph():
    """v2 架构不再使用 LangGraph 编排。保留仅为兼容旧 import（返回 None）。"""
    logger.warning(
        "[v2] build_diagnostic_graph() 已废弃，诊断编排请使用 services.diagnosis_orchestrator"
    )
    return None


# ============================================================
# 诊断运行入口（确定性编排 · P0 修复）
# ============================================================

async def run_diagnostic(
    *,
    run_id: str,
    project_version_id: str,
    period: str,
    scope: Optional[dict[str, Any]] = None,
    org_snapshot_id: Optional[str] = None,
    trace_id: Optional[str] = None,
    user_id: Optional[str] = None,
    inputs: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """诊断运行入口：确定性编排（P0 修复）

    v2 曾把此处重定向到 DiagnosticSystemAgent（AI 顾问），导致 live run 只产出
    AI 草稿、不生成确定性信号/诊断卡。现改为调用 `services.diagnosis_orchestrator`
    （确定性流水线控制器），AI 仅作为可选增强阶段（默认关闭）。

    AI 增强需显式开启：inputs={"ai_enrich": True}。
    """
    from services.diagnosis_orchestrator import run_diagnostic as _orchestrate

    ai_enrich = bool((inputs or {}).get("ai_enrich", False))
    return await asyncio.to_thread(
        _orchestrate,
        run_id=run_id,
        project_version_id=project_version_id,
        period=period,
        scope=scope,
        org_snapshot_id=org_snapshot_id,
        user_id=user_id,
        trace_id=trace_id,
        ai_enrich=ai_enrich,
    )


__all__ = ["DiagnosticState", "build_diagnostic_graph", "run_diagnostic"]
