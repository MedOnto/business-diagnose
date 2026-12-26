"""AI 顾问 API - 5 个端点（v2 架构）

v2 架构（2026-07-25）：
- 5 个 LLM 驱动的 AI 顾问 Skill
- 单一入口：POST /api/v1/advisor/{metric|rule|strategy|report-narrate|case-explain}
- 调用 DiagnosticSystemAgent 路由到对应 Skill
- 返回结构化草稿（不直接落库）
"""
from __future__ import annotations

import uuid
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, HTTPException
from loguru import logger
from pydantic import BaseModel, Field

from agents import run_advisor
from utils.jwt_auth import UserContext, current_user


router = APIRouter(tags=["advisor"])


# ============================================================
# Request/Response 模型
# ============================================================

class AdvisorRequest(BaseModel):
    """通用 AI 顾问请求"""
    intent: str = Field(..., description="Skill intent")
    user_input: str = Field(..., description="用户自然语言输入")
    project_version_id: Optional[str] = Field(None, description="项目版本 ID")
    run_id: Optional[str] = Field(None, description="诊断运行 ID（report_narrator 用）")
    case_id: Optional[str] = Field(None, description="案例 ID（case_explainer 用）")
    period: Optional[str] = Field(None, description="周期")
    extra: Optional[dict[str, Any]] = Field(None, description="额外参数")


class AdvisorResponse(BaseModel):
    """通用 AI 顾问响应"""
    skill_name: str
    draft: dict[str, Any] = Field(default_factory=dict)
    explanation: str = ""
    context: dict[str, Any] = Field(default_factory=dict)
    trace_id: str
    success: bool = True
    error: Optional[str] = None


# ============================================================
# 5 个端点
# ============================================================

@router.post("/metric", response_model=AdvisorResponse)
async def advisor_metric(
    payload: AdvisorRequest,
    user: UserContext = Depends(current_user),
):
    """指标 AI 助手：自然语言 → 指标定义草稿

    Body:
        - intent: "metric_config"（固定）
        - user_input: 如"我要监控华南区代表的招待费月异常"
        - project_version_id: 当前项目版本

    Returns:
        - draft: 指标定义 JSON
        - explanation: AI 自然语言解释
        - existing_metrics: 已有指标列表
        - similar_metrics: 相似指标
    """
    trace_id = f"adv_metric_{uuid.uuid4().hex[:12]}"
    try:
        output = await run_advisor(
            intent="metric_config",
            user_input=payload.user_input,
            project_version_id=payload.project_version_id,
            trace_id=trace_id,
            user_id=user.get("user_id"),
        )
        return AdvisorResponse(
            skill_name="metric_advisor",
            draft=output.artifacts.get("draft", {}),
            explanation=output.artifacts.get("explanation", ""),
            context={
                **output.artifacts.get("context", {}),
                "existing_metrics": output.artifacts.get("existing_metrics", []),
                "similar_metrics": output.artifacts.get("similar_metrics", []),
            },
            trace_id=trace_id,
        )
    except Exception as e:
        logger.exception(f"advisor_metric 失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rule", response_model=AdvisorResponse)
async def advisor_rule(
    payload: AdvisorRequest,
    user: UserContext = Depends(current_user),
):
    """规则 AI 助手：自然语言 → YAML DSL 草稿

    Body:
        - intent: "rule_config"（固定）
        - user_input: 如"D2 费用 > 12000 元时标红"

    Returns:
        - draft: 规则列表 JSON
        - yaml_text: YAML 字符串
        - existing_rules: 已有规则
        - conflicts: 冲突检测
    """
    trace_id = f"adv_rule_{uuid.uuid4().hex[:12]}"
    try:
        output = await run_advisor(
            intent="rule_config",
            user_input=payload.user_input,
            project_version_id=payload.project_version_id,
            trace_id=trace_id,
            user_id=user.get("user_id"),
        )
        return AdvisorResponse(
            skill_name="rule_advisor",
            draft=output.artifacts.get("draft", {}),
            explanation=output.artifacts.get("explanation", ""),
            context={
                **output.artifacts.get("context", {}),
                "yaml_text": output.artifacts.get("yaml_text", ""),
                "existing_rules": output.artifacts.get("existing_rules", []),
                "conflicts": output.artifacts.get("conflicts", []),
            },
            trace_id=trace_id,
        )
    except Exception as e:
        logger.exception(f"advisor_rule 失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/strategy", response_model=AdvisorResponse)
async def advisor_strategy(
    payload: AdvisorRequest,
    user: UserContext = Depends(current_user),
):
    """策略 AI 助手：自然语言 → 策略 + 动作序列草稿

    Body:
        - intent: "strategy_config"（固定）
        - user_input: 如"标红后 3 天内抄送地区经理"

    Returns:
        - draft: 策略 + actions JSON
        - existing_strategies: 已有策略
        - suggested_template: 建议复用的审批流模板
    """
    trace_id = f"adv_strategy_{uuid.uuid4().hex[:12]}"
    try:
        output = await run_advisor(
            intent="strategy_config",
            user_input=payload.user_input,
            project_version_id=payload.project_version_id,
            trace_id=trace_id,
            user_id=user.get("user_id"),
        )
        return AdvisorResponse(
            skill_name="strategy_advisor",
            draft=output.artifacts.get("draft", {}),
            explanation=output.artifacts.get("explanation", ""),
            context={
                **output.artifacts.get("context", {}),
                "existing_strategies": output.artifacts.get("existing_strategies", []),
                "suggested_template": output.artifacts.get("suggested_template"),
            },
            trace_id=trace_id,
        )
    except Exception as e:
        logger.exception(f"advisor_strategy 失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/report-narrate", response_model=AdvisorResponse)
async def advisor_report_narrate(
    payload: AdvisorRequest,
    user: UserContext = Depends(current_user),
):
    """报告 AI 解读：run_id → 业务解读文本

    Body:
        - run_id: 诊断运行 ID
        - period: 周期

    Returns:
        - draft: { narrative, health_score, health_level, top_findings, suggestions }
    """
    trace_id = f"adv_report_{uuid.uuid4().hex[:12]}"
    if not payload.run_id:
        raise HTTPException(status_code=400, detail="run_id 必填")
    try:
        output = await run_advisor(
            intent="report_narrate",
            user_input=payload.user_input or f"为 run {payload.run_id} 生成报告解读",
            project_version_id=payload.project_version_id,
            run_id=payload.run_id,
            trace_id=trace_id,
            user_id=user.get("user_id"),
        )
        artifacts = output.artifacts
        return AdvisorResponse(
            skill_name="report_narrator",
            draft={
                "narrative": artifacts.get("explanation", ""),
                "health_score": artifacts.get("draft", {}).get("health_score", 100),
                "health_level": artifacts.get("draft", {}).get("health_level", "健康"),
                "top_findings": artifacts.get("draft", {}).get("top_findings", []),
                "suggestions": artifacts.get("draft", {}).get("suggestions", []),
            },
            explanation=artifacts.get("explanation", ""),
            context=artifacts.get("context", {}),
            trace_id=trace_id,
        )
    except Exception as e:
        logger.exception(f"advisor_report_narrate 失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/case-explain", response_model=AdvisorResponse)
async def advisor_case_explain(
    payload: AdvisorRequest,
    user: UserContext = Depends(current_user),
):
    """案例 AI 解释：case_id → 解释 + 根因 + 建议

    Body:
        - case_id: 案例 ID
        - user_input: 可选补充问题

    Returns:
        - draft: { explanation, root_causes, suggestions, comment_id }
    """
    trace_id = f"adv_case_{uuid.uuid4().hex[:12]}"
    if not payload.case_id:
        raise HTTPException(status_code=400, detail="case_id 必填")
    try:
        output = await run_advisor(
            intent="case_explain",
            user_input=payload.user_input or f"解释 case {payload.case_id}",
            case_id=payload.case_id,
            project_version_id=payload.project_version_id,
            trace_id=trace_id,
            user_id=user.get("user_id"),
        )
        artifacts = output.artifacts
        return AdvisorResponse(
            skill_name="case_explainer",
            draft={
                "explanation": artifacts.get("explanation", ""),
                "root_causes": artifacts.get("draft", {}).get("root_causes", []),
                "suggestions": artifacts.get("draft", {}).get("suggestions", []),
                "comment_id": artifacts.get("context", {}).get("comment_id"),
            },
            explanation=artifacts.get("explanation", ""),
            context=artifacts.get("context", {}),
            trace_id=trace_id,
        )
    except Exception as e:
        logger.exception(f"advisor_case_explain 失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================
# 辅助端点
# ============================================================

@router.get("/skills")
async def list_advisor_skills_endpoint(user: UserContext = Depends(current_user)):
    """列出所有可用的 AI 顾问 Skill"""
    from agents import list_advisor_skills
    return {
        "skills": list_advisor_skills(),
        "count": len(list_advisor_skills()),
    }


__all__ = ["router"]
