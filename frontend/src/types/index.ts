// 集团业务诊断系统 - 类型定义
// 零 any；索引签名统一使用 [key: string]: unknown

// ===== 枚举类型 =====

// 灯色：业务健康度信号（4 色不变，架构硬约束 §2.1 #2 / 附录 A #3 / #11）
export type Color = 'GREEN' | 'YELLOW' | 'RED' | 'BLACK';

// 处置标签：可叠加在任意灯色上（不修改基础 4 色）
// P0/P1/P2 = 紧急级别；FOCUS = 关注；RISK = 风险；VETO_ABS = 一票否决（合规）
export type DispositionTag = 'P0' | 'P1' | 'P2' | 'FOCUS' | 'RISK' | 'VETO_ABS';

// 灯色展示：基础灯色 + 可选处置标签
export interface ColorDisplay {
  color: Color;
  tags?: DispositionTag[];
}

// 响应级别：P0/P1/P2，可空（部分信号未触发响应链）
export type ResponseLevel = 'P0' | 'P1' | 'P2' | null;

// 工作流状态（11 态 + 兜底）
export type WorkflowState =
  | 'DRAFT'
  | 'DATA_READY'
  | 'DATA_BLOCKED'
  | 'DIAGNOSED'
  | 'PUBLISHED'
  | 'FEEDBACK_PENDING'
  | 'PLAN_PENDING'
  | 'APPROVAL_PENDING'
  | 'IN_PROGRESS'
  | 'REVIEW_PENDING'
  | 'CLOSED'
  | 'PARTIAL'
  | 'UNRESOLVED'
  | 'ESCALATED'
  | 'CANCELLED';

// ===== 用户与认证 =====

export interface User {
  user_id: string;
  person_id?: string | null;
  name: string;
  roles: string[];
  permissions: string[];
  org_id?: string | null;
  org_level?: string | null;
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: User;
}

// ===== 项目 =====

export interface Project {
  id: string;
  code: string;
  name: string;
  owner?: string;
  domain_scope?: string;
  lifecycle?: string;
  status: string;
  description?: string;
  created_at?: string;
  updated_at?: string;
}

export interface ProjectVersion {
  id: string;
  project_id: string;
  version: string;
  ten_field_spec: string | Record<string, unknown>;
  effective_from?: string;
  effective_to?: string;
  approval_status: string;
  approved_by?: string;
  approved_at?: string;
  status: string;
}

// ===== 指标 =====

export interface MetricDefinition {
  id: string;
  metric_code: string;
  name: string;
  domain: string;
  expression: string;
  grain?: string;
  unit?: string;
  owner?: string;
  version: string;
  description?: string;
}

export interface MetricSnapshot {
  id: string;
  run_id?: string;
  subject_id?: string;
  metric_id: string;
  period?: string;
  value: number;
  lineage?: string;
  source_batch_id?: string;
}

// ===== 规则 =====

export interface RuleSet {
  id: string;
  code: string;
  name: string;
  domain?: string;
  layer: 'L1' | 'L2' | 'L3' | 'L4';
  description?: string;
}

export interface RuleVersion {
  id: string;
  ruleset_id: string;
  version: string;
  dsl: string;
  effective_from?: string;
  effective_to?: string;
  approval_status: string;
  change_note?: string;
}

// ===== 数据接入 =====

export interface IngestionBatch {
  id: string;
  contract_id: string;
  period: string;
  checksum?: string;
  row_count?: number;
  status: string;
  ingested_at?: string;
}

export interface DataQualityResult {
  id: string;
  batch_id: string;
  rule_id?: string;
  score: number;
  issue_count: number;
  decision: 'PASS' | 'WARN' | 'FAIL';
  details?: string;
  checked_at?: string;
}

// ===== 诊断运行 =====

export interface DiagnosticRun {
  id: string;
  project_version_id: string;
  period: string;
  scope_id?: string;
  status: string;
  model_version?: string;
  started_at?: string;
  completed_at?: string;
  progress: number;
  error_msg?: string;
  result_reason?: string;
}

// ===== 诊断信号 =====

export interface DiagnosticSignal {
  id: string;
  run_id: string;
  subject_id: string;
  domain: string;
  level?: string;
  color: Color;
  severity?: string;
  classification?: string;
  response_level?: ResponseLevel;
  metric_snapshot_id?: string;
  rule_execution_id?: string;
  evidence?: string;
}

// ===== 跨域发现 =====

export interface CrossDomainFinding {
  id: string;
  run_id: string;
  subject_id?: string;
  signal_ids: string;
  hypothesis?: string;
  lag?: string;
  confidence: number;
  finding_type?: string;
}

// ===== 诊断卡 =====

export interface DiagnosticCase {
  response_level?: ResponseLevel;
  id: string;
  run_id: string;
  subject_id: string;
  case_code?: string;
  report_template?: string;
  status: string;
  published_at?: string;
  created_at?: string;
  updated_at?: string;
  // M4 双轨人工对照（v2.0）
  manual_color?: Color | null;
  manual_note?: string | null;
  manual_decided_by?: string | null;
  manual_decided_at?: string | null;
  // list_cases 关联字段
  workflow_id?: string | null;
  workflow_state?: string | null;
  workflow_sla_deadline?: string | null;
  workflow_escalated?: number | null;
  color?: Color | null;
}

// ===== 证据包（架构师 11.4） =====

export interface Evidence {
  metricId?: string;
  snapshotId?: string;
  ruleId?: string;
  clause?: string;
  [key: string]: unknown;
}

export interface Provenance {
  diagnosticRunId?: string;
  orgSnapshotId?: string;
  dataCutoff?: string;
  modelVersion?: string;
  [key: string]: unknown;
}

export interface CaseEvidence {
  result: { level: Color; classification?: string; [key: string]: unknown };
  evidence: Evidence[];
  provenance: Provenance;
  humanReviewRequired: boolean;
  traceId?: string;
}

// ===== 工作流 =====

export interface WorkflowInstance {
  id: string;
  case_id: string;
  template_version?: string;
  state: WorkflowState;
  flow_type?: string;
  sla_deadline?: string;
  escalated: number;
}

export interface Task {
  id: string;
  workflow_id?: string;
  case_id?: string;
  assignee: string;
  action: string;
  due_at?: string;
  status: string;
  priority?: string;
  payload?: string;
  completed_at?: string;
}

// ===== 申诉 =====

export interface Appeal {
  id: string;
  case_id: string;
  appellant: string;
  reason?: string;
  evidence?: string;
  status: string;
  decision?: string;
  decided_by?: string;
  decided_at?: string;
  comment?: string;
}

// ===== 改进计划 =====

export interface ImprovementPlan {
  id?: string;
  case_id: string;
  smart_goal?: string;
  actions?: PlanAction[];
  submitted_by?: string;
  submitted_at?: string;
}

export interface PlanAction {
  id?: string;
  plan_id?: string;
  action: string;
  target?: string;
  actual?: string;
  checkpoint_at?: string;
  note?: string;
}

// ===== 审计事件 =====

export interface AuditEvent {
  id: string;
  event_type?: string;
  occurred_at?: string;
  actor?: string;
  actor_role?: string;
  action?: string;
  target_type?: string;
  target_id?: string;
  before_hash?: string;
  after_hash?: string;
  reason?: string;
  trace_id?: string;
  metadata?: Record<string, unknown> | string;
  signature?: string;
}

export interface TraceEntitySummary {
  total_events: number;
  trace_count: number;
  standalone_count: number;
  by_type: Record<string, number>;
  by_actor: Record<string, number>;
}

export interface TraceChain {
  trace_id: string;
  event_count: number;
  first_at: string | null;
  last_at: string | null;
  event_types: string[];
  events: AuditEvent[];
}

export interface TraceByEntityResponse {
  entity: { target_type: string; target_id: string };
  summary: TraceEntitySummary;
  chains: TraceChain[];
  standalone: AuditEvent[];
}

// ===== Dashboard =====

export interface DashboardOverview {
  readiness: number;
  card_published: number;
  delivered: number;
  feedback_received: number;
  closed: number;
  overridden: number;
  rerun: number;
  total_cases: number;
  sla_breach_count: number;
  active_runs: number;
}

export interface DashboardTrend {
  period: string;
  case_count: number;
  color_distribution: { color: Color; count: number }[];
}

// M4 双轨人工对照（v2.0 影子试点）
export interface ManualLabelRequest {
  color: Color;
  note?: string;
  signal_id?: string;
}

export interface CaseComparison {
  case_id: string;
  subject_id: string;
  system_color: Color | null;
  manual_color: Color | null;
  manual_decided_by?: string | null;
  manual_decided_at?: string | null;
  manual_note?: string | null;
  agreement: boolean;
  signals: {
    signal_id: string;
    domain: string;
    system_color: Color | null;
    manual_color: Color | null;
    manual_note?: string | null;
    agreement: boolean | null;
  }[];
}

export interface DashboardAccuracy {
  total_labeled: number;
  agreement_count: number;
  disagreement_count: number;
  accuracy: number;
  by_color: Record<Color, number>;
  disagreement_samples: {
    case_id: string;
    subject_id: string;
    period?: string;
    system_color: Color | null;
    manual_color: Color | null;
    manual_decided_by?: string;
    manual_note?: string;
  }[];
}

// v3.2 风险传导链
export interface RiskPropagationLayer {
  layer: number;
  position_code: string;
  label_zh: string;
  label_en: string;
  total_persons: number;
  red_black_count: number;
  red_black_rate: number;
  max_color: Color;
  sample_subjects: Array<{ person_id: string; person_name: string }>;
}

export interface RiskPropagationReport {
  period: string;
  generated_at: string;
  summary: {
    red_reps: number;
    affected_districts: number;
    affected_regions: number;
    max_depth: number;
    period: string;
  };
  layers: RiskPropagationLayer[];
}

// ===== 通用 API 响应 =====

export interface ApiResponse<T> {
  data: T;
  message?: string;
  trace_id?: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page?: number;
  size?: number;
  limit?: number;
  offset?: number;
}

// ===== SSE 事件 =====

export interface SSEEvent<T = unknown> {
  eventId?: string;
  eventType: string;
  summary?: T;
  occurredAt?: string;
  actor?: string;
}

// 全面应用评估（v4.0 · 治理中心 · 推广）
export type M9Action = 'KEEP' | 'OPTIMIZE' | 'RETIRE';
export type M9OverallStatus = 'PASS' | 'WARN' | 'FAIL';

export interface M9Metric {
  value: number;
  target: number;
  status: 'PASS' | 'WARN' | 'INFO' | 'FAIL';
}

export interface M9RuleCard {
  rule_version_id: string;
  rule_set_id?: string;
  version?: string;
  fire_count: number;
  action: M9Action;
  reason: string;
  note: string;
}

export interface M9RuleEvaluation {
  overall_status: M9OverallStatus;
  metrics: {
    hit_rate: M9Metric;
    false_positive_rate: M9Metric;
    appeal_rate: M9Metric;
    retire_rate: M9Metric;
  };
  totals: {
    total_rules: number;
    fired_rules: number;
    total_executions: number;
    total_appeals: number;
    uphold_appeals: number;
    retired_total: number;
    retired_approved: number;
  };
  actions: { keep: number; optimize: number; retire: number };
  rule_cards: M9RuleCard[];
  ai_capability: string;
  ai_note: string;
}

export interface M9TopCause {
  code: string;
  label: string;
  count: number;
  suggestion: string;
}

export interface M9RootCause {
  total: number;
  confirmed: number;
  by_taxonomy: Array<{ code: string; count: number }>;
  taxonomy_meta: Record<string, string>;
}

export interface M9CrossDomainRootcause {
  overall_status: M9OverallStatus;
  ai_capability: string;
  ai_do: string;
  ai_dont: string;
  cross_domain: {
    total_findings: number;
    by_type: Record<string, number>;
    avg_confidence: number;
  };
  root_cause: M9RootCause;
  top_recommendations: M9TopCause[];
  top_causes: Array<Record<string, unknown>>;
}

export interface M9ProjectStatus {
  code: string;
  name: string;
  owner?: string;
  lifecycle?: string;
  status?: string;
  versions: number;
  latest_version?: string;
  latest_approval?: string;
}

export interface M9ProjectTemplateCenter {
  overall_status: M9OverallStatus;
  adr: string;
  ten_field_template: Record<string, string>;
  existing_projects: M9ProjectStatus[];
  demo_new_project: Record<string, unknown>;
  metrics: {
    total_projects: number;
    active_versions: number;
    config_driven_ratio: number;
  };
}

export interface M9AccuracyEvidence {
  latest: {
    period?: string;
    version?: string;
    rate: number;
    target: number;
    status: string;
  };
  trajectory: Array<{
    period?: string;
    version?: string;
    accuracy?: number;
    total_labeled?: number;
    agreement?: number;
    status?: string;
    note?: string;
  }>;
  manual_labeled_count: number;
}

export interface M9RolloutGovernance {
  overall_status: M9OverallStatus;
  version: string;
  version_doc: string;
  accuracy_evidence: M9AccuracyEvidence;
  rollout_coverage: Record<string, unknown>;
  change_control: Record<string, unknown>;
  agent_evaluation: {
    high_confidence_findings: number;
    total_findings: number;
    agent_pass_rate: number;
    ai_capability: string;
    ai_do: string;
    ai_dont: string;
  };
  closure_rate: number;
  metrics: {
    accuracy_pass: boolean;
    rollout_ok: boolean;
    audit_complete: boolean;
    agent_eval_ok: boolean;
    closure_ok: boolean;
  };
}

// ===== 跨企业 / 跨 BU 复用（2028，治理中心 · 跨企业） =====

export interface M10CommonCapability {
  id: string;
  name: string;
  owner: string;
  reuse_rate: number;
  note: string;
}

export interface M10SpecificCapability {
  id: string;
  name: string;
  owner: string;
  configurable: boolean;
  note: string;
}

export interface M10BusinessAbstraction {
  overall_status: M9OverallStatus;
  common_count: number;
  specific_count: number;
  reuse_ratio: number;
  common_capabilities: M10CommonCapability[];
  specific_capabilities: M10SpecificCapability[];
  abstraction_principle: string;
  milestone: string;
  ai_note: string;
}

export interface M10Tenant {
  id: string;
  name: string;
  industry: string;
  bu: string;
  projects: number;
  rule_sets: number;
  status: string;
  joined_at: string;
  note: string;
}

export interface M10TenantIsolation {
  overall_status: M9OverallStatus;
  tenant_count: number;
  active_tenants: number;
  onboarding_tenants: number;
  tenants: M10Tenant[];
  isolation_check: Record<string, { isolated: boolean; key: string; policy: string }>;
  cross_tenant_queries: Array<{ sql: string; blocked: boolean; reason: string }>;
  isolation_principle: string;
  milestone: string;
}

export interface M10IndustryTemplate {
  code: string;
  name: string;
  version: string;
  tenant_id: string;
  owner: string;
  description: string;
  domain_scope: string;
  lifecycle: string;
  object_scope: string;
  key_metrics: string[];
  key_rules: string[];
  report_templates: string[];
  compliance_rules: string[];
  industry_benchmark: Record<string, string>;
  ready: boolean;
}

export interface M10IndustryTemplateReport {
  overall_status: M9OverallStatus;
  industry_count: number;
  ready_count: number;
  industries: M10IndustryTemplate[];
  reuse_metrics: Record<string, string>;
  milestone: string;
  ai_note: string;
}

export interface M10ReadinessItem {
  id: string;
  category: string;
  item: string;
  weight: number;
  status: string;
  evidence: string;
}

export interface M10KnowledgeLayer {
  layer: string;
  name: string;
  description: string;
  count: number;
  examples: string[];
  visibility_rule: string;
}

export interface M10TemplateMarketItem {
  template_code: string;
  name: string;
  publisher: string;
  version: string;
  subscribers: number;
  rating: number;
  status: string;
  industry: string;
  price_tier: string;
  updated_at: string;
}

export interface M10Readiness {
  overall_status: M9OverallStatus;
  version: string;
  version_doc: string;
  readiness: {
    checklist: M10ReadinessItem[];
    score: number;
    pass_count: number;
    warn_count: number;
    total: number;
  };
  knowledge_layers: M10KnowledgeLayer[];
  knowledge_total: number;
  template_marketplace: M10TemplateMarketItem[];
  metrics: {
    readiness_pass: boolean;
    knowledge_layered: boolean;
    marketplace_published: boolean;
    tenants_onboarded: number;
  };
  milestone: string;
  ai_note: string;
}

// ============================================================
// 工作协同统一门户（架构师 ADR-01）
// ============================================================

export interface PipelineStageStatus {
  key: 'data' | 'rules' | 'runs' | 'workflow';
  status: 'PASS' | 'WARN' | 'FAIL' | 'PENDING' | 'RUNNING';
  metric: string;
  detail?: string;
  link: string;
}

export interface TodoItem {
  id: string;
  type: 'appeal' | 'plan' | 'approval' | 'review' | 'workflow';
  title: string;
  due_at?: string | null;
  link: string;
  // G-2 任务过载治理（v7 §8.1）：合并 + 优先级 + 阀门
  subject_id?: string | null;
  color?: 'BLACK' | 'RED' | 'YELLOW' | 'GREEN' | string | null;
  priority_score?: number;
}

/** 合并后的主体待办条目：同 subject_id 多个 TodoItem 折叠为一个 */
export interface MergedTodo {
  subject_id: string;
  highest_color: 'BLACK' | 'RED' | 'YELLOW' | 'GREEN' | string;
  highest_priority_score: number;
  count: number;
  by_type: Record<string, number>;
  items: TodoItem[];
  /** 是否被阀门截断（false = 全部展示；true = 超出阀值，仅展示前 N 项） */
  truncated: boolean;
}

export interface ActivityItem {
  id: string;
  actor: string;
  action: string;
  target: string;
  target_type: string;
  occurred_at: string;
}

export interface RecentProject {
  id: string;
  code: string;
  name: string;
  status: string;
  todo_count: number;
  link: string;
}

// 治理中心状态条
export interface GovernanceStatusItem {
  key:
    | 'pilot_readiness'
    | 'three_layer_coverage'
    | 'pdca_monitor'
    | 'knowledge_hub'
    | 'rollout_assessment'
    | 'cross_tenant';
  label: string;
  metric: string;
  rate: number;
  status: 'PASS' | 'WARN' | 'FAIL' | 'PENDING';
  link: string;
}

export interface GovernanceStatusBarReport {
  period: string;
  overall_status: 'PASS' | 'WARN' | 'FAIL' | 'PENDING';
  items: GovernanceStatusItem[];
}

// ============================================================
// v7.3 12 域治理仪表盘
// ============================================================
export type LightColor = 'GREEN' | 'YELLOW' | 'RED' | 'BLACK';
export type DomainStatus = 'READY' | 'RESERVED';
export type DomainRing = 'outcome' | 'direct' | 'indirect' | 'constraint';

export interface DomainDashboardCard {
  code: string;
  name_zh: string;
  name_en: string;
  ring: DomainRing;
  ring_zh: string;
  ring_en: string;
  subitems: string[];
  status: DomainStatus;
  rule_code: string | null;
  fallback: string | null;
  governance_role: string | null;
  active_projects: number;
  project_samples: Array<{ id: string; code: string; name: string; status: string }>;
  light_distribution: Record<LightColor, number>;
  signal_total: number;
  risk_ratio: number;
  top_subjects: Array<{ subject_id: string; count: number }>;
  last_signal_at: string | null;
}

export interface DomainDashboardOverview {
  total_domains: number;
  ready_count: number;
  reserved_count: number;
  landing_rate: number;
  active_projects_total: number;
  light_total: Record<LightColor, number>;
  top_by_projects: Array<{
    code: string;
    name_zh: string;
    active_projects: number;
    status: DomainStatus;
  }>;
}

export interface DomainDashboardRing {
  key: DomainRing;
  label_zh: string;
  label_en: string;
  order: number;
}

export interface DomainDashboardReport {
  period: string;
  generated_at: string;
  overview: DomainDashboardOverview;
  rings: DomainDashboardRing[];
  domains: DomainDashboardCard[];
}

// ===== 八段报告（v3.2 · 诊断卡详情"报告" Tab） =====
export type SectionStatus = 'ok' | 'empty' | 'warning' | 'critical';

export interface ReportSectionBase<T = unknown> {
  status: SectionStatus;
  data: T;
}

export interface ReportDataCollection {
  case_id: string;
  subject_id: string;
  period: string;
  run_id: string;
  model_version: string | null;
  run_status: string | null;
  snapshot_count: number;
  source_batch_count: number;
  period_coverage_pct: number;
  started_at: string | null;
  completed_at: string | null;
}

export interface ReportRuleHitDomain {
  domain: string;
  signal_count: number;
  hit_count: number;
  max_color: Color | null;
  max_color_code: number;
  classifications: string[];
  response_levels: string[];
}

export interface ReportRuleHits {
  total_signals: number;
  total_rule_executions: number;
  by_domain: ReportRuleHitDomain[];
}

export interface ReportCrossDomainItem {
  id: string;
  finding_type: string | null;
  hypothesis: string | null;
  lag: string | null;
  confidence: number | null;
  domains: string[];
  evidence: Record<string, unknown>;
}

export interface ReportCrossDomain {
  count: number;
  items: ReportCrossDomainItem[];
}

export interface ReportRootCauseItem {
  source_finding_id: string | null;
  statement: string | null;
  confidence: number | null;
  lag: string | null;
}

export interface ReportRootCause {
  count: number;
  items: ReportRootCauseItem[];
}

export interface ReportHistoryItem {
  period: string;
  color: Color | null;
}

export interface ReportHistoricalCompare {
  current_color: Color | null;
  history: ReportHistoryItem[];
}

export interface ReportImprovementItem {
  priority: 'P0' | 'P1' | 'P2' | 'P3' | string;
  domain: string;
  action: string;
  source: string;
}

export interface ReportImprovementSuggest {
  count: number;
  items: ReportImprovementItem[];
}

export interface ReportRiskAlertItem {
  level: 'INFO' | 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL' | string;
  code: string;
  message: string;
}

export interface ReportRiskAlert {
  alert_count: number;
  items: ReportRiskAlertItem[];
}

export interface ReportAuditRef {
  id: string;
  event_type: string | null;
  occurred_at: string | null;
  actor: string | null;
  action: string | null;
}

export interface ReportAuditIndex {
  audit_recent: ReportAuditRef[];
}

export interface CaseReportSections {
  case_id: string;
  subject_id: string;
  period: string;
  generated_at: string;
  sections: {
    data_collection: ReportSectionBase<ReportDataCollection>;
    rule_hits: ReportSectionBase<ReportRuleHits>;
    cross_domain: ReportSectionBase<ReportCrossDomain>;
    root_cause: ReportSectionBase<ReportRootCause>;
    historical_compare: ReportSectionBase<ReportHistoricalCompare>;
    improvement_suggest: ReportSectionBase<ReportImprovementSuggest>;
    risk_alert: ReportSectionBase<ReportRiskAlert>;
    audit_index: ReportSectionBase<ReportAuditIndex>;
  };
}

// ===== 跨域发现（v3.2 因果分析页） =====
export interface CrossDomainFindingSummary {
  id: string;
  run_id: string;
  subject_id: string | null;
  signal_ids: string[];
  hypothesis: string | null;
  lag: string | null;
  confidence: number | null;
  finding_type: string | null;
  period: string | null;
  evidence: Record<string, unknown>;
  created_at: string | null;
}

export interface CrossDomainFindingListResponse {
  total: number;
  period: string | null;
  by_type: Record<string, number>;
  items: CrossDomainFindingSummary[];
}

// ===== 多诊断项目插件化类型 =====

// 输出字段定义（由后端插件 Schema 驱动）
export interface FieldDefinition {
  name: string;
  label: string;
  type: 'number' | 'percent' | 'text' | 'badge';
  format: string | null;
  group: string;
  description: string;
}

// 灯色规则
export interface ColorRule {
  label: string;
  icon: string;
  badge: string;
  description: string;
}

// 输出分类规则
export interface ClassificationRule {
  label: string;
  color: string;
  response_level: string | null;
  description: string;
}

// ===== AI 顾问 Skill 类型（v2 架构 2026-07-25） =====

// 通用 AI 顾问请求
export interface AdvisorRequest {
  intent: string;
  user_input: string;
  project_version_id?: string | null;
  run_id?: string | null;
  case_id?: string | null;
  period?: string | null;
  extra?: Record<string, unknown> | null;
}

// 通用 AI 顾问响应
export interface AdvisorResponse {
  skill_name: string;
  draft: Record<string, unknown>;
  explanation: string;
  context: Record<string, unknown>;
  trace_id: string;
  success: boolean;
  error?: string | null;
}

// 指标 AI 助手草稿
export interface MetricAdvisorDraft {
  metric_name?: string;
  domain?: string;
  unit?: string;
  expression?: string;
  yellow_threshold?: number | null;
  red_threshold?: number | null;
  black_threshold?: number | null;
  scope_filter?: Record<string, unknown>;
  description?: string;
  [key: string]: unknown;
}

// 规则 AI 助手草稿
export interface RuleAdvisorDraft {
  rules?: Array<{
    rule_name: string;
    color: string;
    priority?: string;
    condition: string;
    scope_filter?: Record<string, unknown>;
    description?: string;
    [key: string]: unknown;
  }>;
  [key: string]: unknown;
}

// 策略 AI 助手草稿
export interface StrategyAdvisorDraft {
  strategy_name?: string;
  trigger_color?: string;
  spec?: Record<string, unknown>;
  actions?: Array<{
    type: string;
    target?: string;
    params?: Record<string, unknown>;
    [key: string]: unknown;
  }>;
  [key: string]: unknown;
}

// 报告 AI 解读草稿
export interface ReportNarratorDraft {
  narrative: string;
  health_score: number;
  health_level: string;
  top_findings: Array<Record<string, unknown>>;
  suggestions: Array<{
    priority?: string;
    action: string;
    source?: string;
    [key: string]: unknown;
  }>;
  [key: string]: unknown;
}

// 案例 AI 解释草稿
export interface CaseExplainerDraft {
  explanation: string;
  root_causes: Array<{
    statement: string;
    confidence?: number;
    [key: string]: unknown;
  }>;
  suggestions: Array<{
    priority?: string;
    action: string;
    [key: string]: unknown;
  }>;
  comment_id?: string;
  [key: string]: unknown;
}

// AI 顾问 Skill 列表项
export interface AdvisorSkillInfo {
  name: string;
  description: string;
  intents: string[];
  ui: {
    label: string;
    icon: string;
    placeholder: string;
  };
}

// 项目输出Schema（后端插件提供，前端动态渲染）
export interface ProjectSchema {
  project_type: string;
  fields: FieldDefinition[];
  color_rules: Record<string, ColorRule>;
  classification_rules: Record<string, ClassificationRule>;
}
