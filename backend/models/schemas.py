"""Pydantic v2 请求/响应模型 - 与 entities.py 对齐

只列出 API 路由直接需要的模型，避免重复定义。
所有模型使用 `model_config = ConfigDict(from_attributes=True)` 以便从 sqlite3.Row 转换。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class ORMBase(BaseModel):
    """统一 ORM 转换基类"""
    model_config = ConfigDict(from_attributes=True)


# ============================================================
# 通用枚举（字符串字面量类型，简化版）
# ============================================================

class Color:
    GREEN = "GREEN"
    YELLOW = "YELLOW"
    RED = "RED"
    BLACK = "BLACK"


class ResponseLevel:
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"


class WorkflowState:
    DRAFT = "DRAFT"
    DATA_READY = "DATA_READY"
    DATA_BLOCKED = "DATA_BLOCKED"
    DIAGNOSED = "DIAGNOSED"
    PUBLISHED = "PUBLISHED"
    FEEDBACK_PENDING = "FEEDBACK_PENDING"
    PLAN_PENDING = "PLAN_PENDING"
    APPROVAL_PENDING = "APPROVAL_PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    REVIEW_PENDING = "REVIEW_PENDING"
    CLOSED = "CLOSED"
    PARTIAL = "PARTIAL"
    UNRESOLVED = "UNRESOLVED"
    ESCALATED = "ESCALATED"
    CANCELLED = "CANCELLED"


class AppealState:
    NO_APPEAL = "NO_APPEAL"
    APPEALED = "APPEALED"
    UPHELD = "UPHELD"
    OVERTURNED = "OVERTURNED"


# ============================================================
# 项目与版本
# ============================================================

class ProjectCreate(BaseModel):
    code: str
    name: str
    owner: Optional[str] = None
    project_type: str = "ENTERTAINMENT"
    domain_scope: Optional[str] = None
    lifecycle: Optional[str] = None
    description: Optional[str] = None


class ProjectResponse(ORMBase):
    id: str
    code: str
    name: str
    owner: Optional[str]
    project_type: Optional[str] = "ENTERTAINMENT"
    domain_scope: Optional[str]
    lifecycle: Optional[str]
    status: str
    description: Optional[str]
    created_at: Optional[datetime] = None


class ProjectVersionCreate(BaseModel):
    version: str
    ten_field_spec: dict[str, Any] = Field(description="项目模板 10 字段规格")
    effective_from: Optional[str] = None
    effective_to: Optional[str] = None


class ProjectVersionResponse(ORMBase):
    id: str
    project_id: str
    version: str
    ten_field_spec: str
    effective_from: Optional[datetime]
    effective_to: Optional[datetime]
    approval_status: str
    approved_by: Optional[str]
    approved_at: Optional[datetime]
    status: str


# ============================================================
# 指标
# ============================================================

class MetricDefinitionCreate(BaseModel):
    metric_code: str
    name: str
    domain: str
    expression: str
    grain: Optional[str] = None
    unit: Optional[str] = None
    owner: Optional[str] = None
    version: str = "1.0.0"
    description: Optional[str] = None


class MetricDefinitionResponse(ORMBase):
    id: str
    metric_code: str
    name: str
    domain: str
    expression: str
    grain: Optional[str]
    unit: Optional[str]
    owner: Optional[str]
    version: str
    description: Optional[str]


class MetricLineageResponse(BaseModel):
    metric_id: str
    metric_code: str
    expression: str
    formula_version: str
    source_batches: list[str]
    org_snapshot_id: Optional[str]
    time_grain: Optional[str]


# ============================================================
# 规则
# ============================================================

class RuleSetCreate(BaseModel):
    code: str
    name: str
    domain: Optional[str]
    layer: str = Field(description="L1/L2/L3/L4")
    description: Optional[str] = None


class RuleVersionCreate(BaseModel):
    version: str
    dsl: str = Field(description="YAML DSL 字符串")
    effective_from: Optional[str] = None
    effective_to: Optional[str] = None
    change_note: Optional[str] = None


class RuleVersionResponse(ORMBase):
    id: str
    ruleset_id: str
    version: str
    dsl: str
    effective_from: Optional[str]
    effective_to: Optional[str]
    approval_status: str
    change_note: Optional[str]


class RuleSimulationRequest(BaseModel):
    sample_subject_ids: list[str]
    options: Optional[dict[str, Any]] = None


class RuleSimulationResponse(BaseModel):
    rule_version_id: str
    total: int
    changed: int
    diff: list[dict[str, Any]]


class RuleChangeProposalCreate(BaseModel):
    rule_version_id: str
    evidence: list[str]
    expected_impact: str
    proposal_text: str


# ============================================================
# 数据接入
# ============================================================

class IngestionBatchCreate(BaseModel):
    contract_id: str
    period: str
    checksum: Optional[str] = None
    row_count: Optional[int] = None


class IngestionBatchResponse(ORMBase):
    id: str
    contract_id: str
    period: str
    checksum: Optional[str]
    row_count: Optional[int]
    status: str
    ingested_at: Optional[datetime]


class DataQualityValidateResponse(BaseModel):
    batch_id: str
    score: float
    issue_count: int
    decision: str = Field(description="PASS / FAIL / WARN")
    details: Optional[dict[str, Any]] = None


# ============================================================
# 诊断运行
# ============================================================

class DiagnosticRunCreate(BaseModel):
    project_version_id: str
    period: str
    scope_id: Optional[str] = None
    idempotency_key: Optional[str] = Field(default=None, min_length=1, max_length=64)


class DiagnosticRunResponse(ORMBase):
    id: str
    project_version_id: str
    period: str
    scope_id: Optional[str]
    status: str
    model_version: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    progress: int
    error_msg: Optional[str]


# ============================================================
# 诊断信号与证据
# ============================================================

class Evidence(BaseModel):
    metric_id: Optional[str] = None
    metric_value: Optional[float] = None
    snapshot_id: Optional[str] = None
    rule_id: Optional[str] = None
    rule_version: Optional[str] = None
    clause: Optional[str] = None
    description: Optional[str] = None


class Provenance(BaseModel):
    diagnostic_run_id: Optional[str] = None
    org_snapshot_id: Optional[str] = None
    data_cutoff: Optional[str] = None
    model_version: Optional[str] = None


class DiagnosticSignalResponse(ORMBase):
    id: str
    run_id: str
    subject_id: str
    domain: str
    level: Optional[str]
    color: Optional[str]
    severity: Optional[str]
    classification: Optional[str]
    response_level: Optional[str]
    evidence: Optional[str]


class EvidencePackageResponse(BaseModel):
    case_id: str
    signals: list[DiagnosticSignalResponse]
    metric_snapshots: list[dict[str, Any]]
    rule_executions: list[dict[str, Any]]
    provenance: Provenance
    trace_id: Optional[str] = None


# ============================================================
# 诊断卡
# ============================================================

class DiagnosticCaseResponse(ORMBase):
    id: str
    run_id: str
    subject_id: str
    case_code: Optional[str]
    report_template: Optional[str]
    status: str
    published_at: Optional[datetime]


class CasePublishRequest(BaseModel):
    recipients: list[str] = Field(default_factory=list)
    workflow_template: Optional[str] = None


class ReportArtifactResponse(ORMBase):
    id: str
    case_id: str
    format: str
    object_uri: Optional[str]
    content: Optional[str]
    content_hash: Optional[str]


# ============================================================
# 工作流与任务
# ============================================================

class WorkflowInstanceResponse(ORMBase):
    id: str
    case_id: str
    template_version: Optional[str]
    state: str
    flow_type: Optional[str]
    sla_deadline: Optional[datetime]
    escalated: int


class TaskResponse(ORMBase):
    id: str
    workflow_id: Optional[str]
    case_id: Optional[str]
    assignee: str
    action: str
    due_at: Optional[datetime]
    status: str
    priority: Optional[str]
    payload: Optional[str]
    completed_at: Optional[datetime]


class AppealCreate(BaseModel):
    appellant: str
    reason: str
    evidence: Optional[list[str]] = None


class AppealDecideRequest(BaseModel):
    decision: str = Field(description="UPHELD / OVERTURNED")
    comment: Optional[str] = None
    corrections: Optional[dict[str, Any]] = None


class ImprovementPlanCreate(BaseModel):
    owner: str
    smart_items: list[dict[str, Any]]
    due_at: str
    actions: Optional[list[dict[str, Any]]] = None


class PlanApproveRequest(BaseModel):
    comment: Optional[str] = None
    approval_token: Optional[str] = None


class PlanRejectRequest(BaseModel):
    reason: str


class CheckpointUpdateRequest(BaseModel):
    action_id: str
    actual: Optional[float] = None
    evidence: Optional[str] = None
    note: Optional[str] = None


class PlanCheckpointRequest(BaseModel):
    """P2 提案 §4.7 改进计划阶段验收（PDCA 闭环）

    - checkpoint_at: 阶段检查点时间（ISO8601）；不传则用 now()
    - attainment_rate: 达成率（0-1）
    - signal_cleared: 信号是否解除（true/false）
    """
    checkpoint_at: Optional[str] = None
    attainment_rate: Optional[float] = None
    signal_cleared: Optional[bool] = None
    note: Optional[str] = None


class CaseReviewRequest(BaseModel):
    attainment: float
    signal_change: Optional[str] = None
    closure_suggestion: str = Field(description="CLOSED / PARTIAL / UNRESOLVED")
    comment: Optional[str] = None


class ManualLabelRequest(BaseModel):
    """M4 双轨人工对照：专家标注人工灯色

    - color: 人工判定的灯色（GREEN/YELLOW/RED/BLACK）
    - note: 标注说明（可选）
    - signal_id: 若提供则标注单个 signal；否则标注整个 case
    """
    color: str = Field(description="GREEN / YELLOW / RED / BLACK")
    note: Optional[str] = None
    signal_id: Optional[str] = None


class EscalateRequest(BaseModel):
    reason_code: str
    target_role: Optional[str] = None


# ============================================================
# 知识
# ============================================================

class KnowledgeCandidateCreate(BaseModel):
    source_case_ids: list[str]
    type: str = Field(description="RULE / CASE / DATA / EXPERIENCE")
    scope: Optional[str] = None
    content: str
    tags: Optional[list[str]] = None


class KnowledgeItemResponse(ORMBase):
    id: str
    type: str
    scope: Optional[str]
    source_case_ids: Optional[str]
    content: str
    status: str
    published_by: Optional[str]
    published_at: Optional[datetime]
    tags: Optional[str]


# ============================================================
# Agent Output（统一 Schema）
# ============================================================

class AgentOutput(BaseModel):
    """统一 Agent 输出结构 - 架构师 4.1"""
    agent_name: str
    conclusion: str
    evidence: list[Evidence] = Field(default_factory=list)
    rule_refs: list[str] = Field(default_factory=list)
    hypothesis: Optional[str] = None
    suggestions: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    human_review_required: bool = False
    provenance: Optional[Provenance] = None
    trace_id: Optional[str] = None


# ============================================================
# 运营看板
# ============================================================

class DashboardMetrics(BaseModel):
    """运营看板 - 架构师 12.1 第 7 项"""
    readiness: int = Field(description="就绪数量")
    card_published: int = Field(description="出卡数量")
    delivered: int = Field(description="触达数量")
    feedback_received: int = Field(description="反馈数量")
    closed: int = Field(description="闭环数量")
    overridden: int = Field(description="改判数量")
    rerun: int = Field(description="重跑数量")
    total_cases: int = 0
    sla_breach_count: int = 0
    active_runs: int = 0


# ============================================================
# 通用响应
# ============================================================

class PaginatedResponse(BaseModel):
    """通用分页响应"""
    items: list[Any]
    total: int
    page: int = 1
    page_size: int = 20


class ErrorResponse(BaseModel):
    error: str
    detail: Optional[str] = None
    trace_id: Optional[str] = None


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str = "1.0.0"
    llm_available: bool = False
    db_path: Optional[str] = None
