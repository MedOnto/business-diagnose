import { useQueryClient } from '@tanstack/react-query';
import { Modal } from '@/components/Modal';
import { PageHeader } from '@/components/layout/PageHeader';
// 集团业务诊断 - 诊断卡详情页
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type FormEvent,
  type ReactNode,
} from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Archive,
  ArrowLeft,
  ArrowUpRight,
  Bell,
  Check,
  FileText,
  Gavel,
  History,
  MessageSquare,
  Plus,
  RefreshCw,
  Scale,
  ShieldCheck,
  Target,
  X,
  type LucideIcon,
} from 'lucide-react';
import { api } from '@/services/api';
import { useAuthStore } from '@/store/authStore';
import { useAppStore } from '@/store/appStore';
import { useProjectSchema } from '@/services/projectSchema';
import { ColorBadge } from '@/components/ColorBadge';
import { EvidencePanel } from '@/components/EvidencePanel';
import { WorkflowTimeline } from '@/components/WorkflowTimeline';
import { ReportSectionView } from '@/components/ReportSectionView';
import { Skeleton } from '@/components/Skeleton';
import { CaseExplainerButton } from '@/components/advisor';
import type {
  AuditEvent,
  CaseComparison,
  CaseEvidence,
  Color,
  CrossDomainFinding,
  DiagnosticCase,
  DiagnosticSignal,
  Evidence,
  ManualLabelRequest,
  ResponseLevel,
  WorkflowInstance,
} from '@/types';

// 响应级别徽章样式
const RESPONSE_LEVEL_STYLES: Record<NonNullable<ResponseLevel>, string> = {
  P0: 'bg-red-100 text-red-700 border-red-200',
  P1: 'bg-yellow-100 text-yellow-700 border-yellow-200',
  P2: 'bg-blue-100 text-blue-700 border-blue-200',
};

// 状态徽章样式
function statusBadgeClass(status: string): string {
  if (status === 'CLOSED') return 'bg-slate-100 text-slate-600 border-slate-200';
  if (status === 'PUBLISHED') return 'bg-blue-50 text-blue-700 border-blue-200';
  if (status === 'ESCALATED') return 'bg-red-50 text-red-700 border-red-200';
  if (status === 'DRAFT') return 'bg-slate-50 text-slate-500 border-slate-200';
  return 'bg-yellow-50 text-yellow-700 border-yellow-200';
}

// 安全读取对象扩展字段
function readExtra<T>(
  obj: Record<string, unknown> | null | undefined,
  key: string
): T | undefined {
  if (!obj || typeof obj !== 'object') return undefined;
  if (key in obj) return obj[key] as T;
  return undefined;
}

// 证据包归一化：兼容后端返回 CaseEvidence 或单条 Evidence
function normalizeEvidence(raw: unknown): CaseEvidence | null {
  if (!raw || typeof raw !== 'object') return null;
  const obj = raw as Record<string, unknown>;
  if (obj.result && typeof obj.result === 'object') {
    return raw as unknown as CaseEvidence;
  }
  // 单条 Evidence 结构 → 包装为 CaseEvidence
  return {
    result: { level: 'YELLOW' as Color },
    evidence: [raw as Evidence],
    provenance: {},
    humanReviewRequired: false,
  };
}

// 申诉表单
interface AppealForm {
  reason: string;
  evidence: string;
}

// 改进计划表单
interface PlanForm {
  smart_goal: string;
  actions: { action: string; target: string; checkpoint_at: string }[];
}

// 审批表单
interface ApprovalForm {
  decision: 'approve' | 'reject';
  comment: string;
}

// 次月复核表单
interface ReviewForm {
  attainment: number;
  signal_cleared: boolean;
  comment: string;
}

// 检查点表单
interface CheckpointForm {
  action: string;
  actual: string;
  note: string;
}

// M4 人工标注表单
interface ManualLabelForm {
  color: Color;
  note: string;
  signal_id: string | null;
}

const EMPTY_APPEAL: AppealForm = { reason: '', evidence: '' };
const EMPTY_PLAN: PlanForm = {
  smart_goal: '',
  actions: [{ action: '', target: '', checkpoint_at: '' }],
};
const EMPTY_APPROVAL: ApprovalForm = { decision: 'approve', comment: '' };
const EMPTY_REVIEW: ReviewForm = { attainment: 100, signal_cleared: true, comment: '' };
const EMPTY_CHECKPOINT: CheckpointForm = { action: '', actual: '', note: '' };
const EMPTY_MANUAL_LABEL: ManualLabelForm = {
  color: 'GREEN',
  note: '',
  signal_id: null,
};

// M4 灯色样式
const COLOR_OPTIONS: {
  value: Color;
  activeCls: string;
  dotCls: string;
  label: string;
}[] = [
  {
    value: 'GREEN',
    activeCls: 'bg-emerald-500 border-emerald-500 text-white',
    dotCls: 'bg-emerald-500',
    label: '绿',
  },
  {
    value: 'YELLOW',
    activeCls: 'bg-yellow-500 border-yellow-500 text-white',
    dotCls: 'bg-yellow-500',
    label: '黄',
  },
  {
    value: 'RED',
    activeCls: 'bg-red-500 border-red-500 text-white',
    dotCls: 'bg-red-500',
    label: '红',
  },
  {
    value: 'BLACK',
    activeCls: 'bg-slate-800 border-slate-800 text-white',
    dotCls: 'bg-slate-800',
    label: '黑',
  },
];

export default function CaseDetailPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const userId = useAuthStore((state) => state.user?.user_id);
  const params = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const selectedProjectId = useAppStore((s) => s.selectedProjectId);
  const { schema } = useProjectSchema();

  // caseId 优先取路由参数，其次取 query
  const caseId: string = params.id ?? searchParams.get('case_id') ?? '';

  // 数据状态
  const [caseData, setCaseData] = useState<DiagnosticCase | null>(null);
  const [signals, setSignals] = useState<DiagnosticSignal[]>([]);
  const [findings, setFindings] = useState<CrossDomainFinding[]>([]);
  const [evidence, setEvidence] = useState<CaseEvidence | null>(null);
  const [workflow, setWorkflow] = useState<WorkflowInstance | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Modal 状态
  const [appealOpen, setAppealOpen] = useState(false);
  const [planOpen, setPlanOpen] = useState(false);
  const [approvalOpen, setApprovalOpen] = useState(false);
  const [reviewOpen, setReviewOpen] = useState(false);
  const [checkpointOpen, setCheckpointOpen] = useState(false);
  // V2.0 新增 Modal
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const [archiveConfirmOpen, setArchiveConfirmOpen] = useState(false);
  // M4 双轨
  const [manualLabelOpen, setManualLabelOpen] = useState(false);
  const [comparison, setComparison] = useState<CaseComparison | null>(null);

  // 表单
  const [appealForm, setAppealForm] = useState<AppealForm>(EMPTY_APPEAL);
  const [planForm, setPlanForm] = useState<PlanForm>(EMPTY_PLAN);
  const [approvalForm, setApprovalForm] = useState<ApprovalForm>(EMPTY_APPROVAL);
  const [reviewForm, setReviewForm] = useState<ReviewForm>(EMPTY_REVIEW);
  const [checkpointForm, setCheckpointForm] = useState<CheckpointForm>(EMPTY_CHECKPOINT);
  const [manualLabelForm, setManualLabelForm] = useState<ManualLabelForm>(EMPTY_MANUAL_LABEL);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // 7 Tab 状态
  const [detailTab, setDetailTab] = useState<
    'overview' | 'evidence' | 'workflow' | 'comparison' | 'audit' | 'report'
  >('overview');

  // 拉取详情及关联数据
  const fetchAll = useCallback(async () => {
    if (!caseId) {
      setError('缺少 caseId');
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const c = await queryClient.fetchQuery({ queryKey: ['cases', 'detail', caseId], queryFn: () => api.cases.get(caseId) });
      setCaseData(c);
      const cExtra = c as unknown as Record<string, unknown>;

      // 并发拉取关联数据
      const [evRaw, evList, cmp] = await Promise.all([
        api.cases.evidence(c.id).catch(() => null),
        api.audit.events({ target_id: c.id }).catch(() => []),
        api.cases.comparison(c.id).catch(() => null),
      ]);
      setSignals(c.signals ?? []);
      setEvidence(normalizeEvidence(evRaw));
      setAuditEvents(evList);
      setComparison(cmp);

      // 跨域发现：尝试从 case 扩展字段读取
      const f = readExtra<CrossDomainFinding[]>(cExtra, 'findings');
      setFindings(Array.isArray(f) ? f : []);

      setWorkflow(c.workflow ?? null);

    } catch {
      setError('加载诊断卡详情失败');
    } finally {
      setLoading(false);
    }
  }, [caseId, queryClient]);

  useEffect(() => {
    void fetchAll();
  }, [fetchAll]);

  // 信号按 domain 分组
  const signalsByDomain = useMemo(() => {
    const map = new Map<string, DiagnosticSignal[]>();
    for (const s of signals) {
      const list = map.get(s.domain) ?? [];
      list.push(s);
      map.set(s.domain, list);
    }
    return map;
  }, [signals]);

  // 推导 case 灯色（取最严重）
  const caseColor = useMemo<Color | undefined>(() => {
    if (signals.length === 0) {
      return readExtra<Color>(
        caseData as unknown as Record<string, unknown>,
        'color'
      );
    }
    const order: Record<Color, number> = { GREEN: 0, YELLOW: 1, RED: 2, BLACK: 3 };
    return signals.reduce<Color>(
      (max, s) => (order[s.color] > order[max] ? s.color : max),
      signals[0].color
    );
  }, [signals, caseData]);

  // 操作按钮显隐
  const status = caseData?.status ?? '';
  const wfState = workflow?.state ?? '';
  const canAppeal = status === 'PUBLISHED' && hasPermission('case:appeal');
  const canCreatePlan = status === 'PUBLISHED' && hasPermission('plan:create');
  const canApprove =
    (status === 'APPROVAL_PENDING' || wfState === 'APPROVAL_PENDING') &&
    hasPermission('plan:approve');
  const requestedAction = searchParams.get('action');
  useEffect(() => {
    if (loading || !caseData || !requestedAction) return;
    if (requestedAction === 'appeal' && canAppeal) setAppealOpen(true);
    if (requestedAction === 'approve' && canApprove) setApprovalOpen(true);
    setSearchParams((previous) => {
      const next = new URLSearchParams(previous);
      next.delete('action');
      return next;
    }, { replace: true });
  }, [loading, caseData, requestedAction, canAppeal, canApprove, setSearchParams]);
  const canCheckpoint =
    (status === 'IN_PROGRESS' || wfState === 'IN_PROGRESS') &&
    hasPermission('plan:checkpoint');
  const canReview = status === 'REVIEW_PENDING' && hasPermission('case:review');
  const isPublished = status === 'PUBLISHED' && hasPermission('case:publish');
  // V2.0 新增操作按钮显隐
  const canFeedback = wfState === 'FEEDBACK_PENDING';
  const canEscalate =
    (wfState === 'FEEDBACK_PENDING' || wfState === 'PLAN_PENDING' || wfState === 'IN_PROGRESS') &&
    hasPermission('workflow:escalate');
  const canUrge =
    wfState === 'FEEDBACK_PENDING' || wfState === 'PLAN_PENDING' || wfState === 'APPROVAL_PENDING';
  const canArchive =
    wfState === 'CLOSED' || wfState === 'PARTIAL' || wfState === 'UNRESOLVED';
  // M4 双轨：专家标注权限
  const canManualLabel = hasPermission('case:manual_label');

  async function refreshAfterAction() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['cases', 'detail', caseId] }),
      queryClient.invalidateQueries({ queryKey: ['cases', 'report', caseId] }),
      queryClient.invalidateQueries({ queryKey: ['cases', 'list'] }),
      queryClient.invalidateQueries({ queryKey: ['cases', 'mine'] }),
    ]);
    await fetchAll();
  }

  // 提交申诉
  async function submitAppeal(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!caseData || !userId) return;
    setSubmitting(true);
    setFormError(null);
    try {
      await api.cases.createAppeal(caseData.id, {
        case_id: caseData.id,
        appellant: userId,
        reason: appealForm.reason,
        evidence: appealForm.evidence,
      });
      setAppealOpen(false);
      setAppealForm(EMPTY_APPEAL);
      await refreshAfterAction();
    } catch {
      setFormError('提交申诉失败');
    } finally {
      setSubmitting(false);
    }
  }

  // 提交改进计划
  async function submitPlan(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!caseData) return;
    setSubmitting(true);
    setFormError(null);
    try {
      await api.cases.createPlan(caseData.id, {
        case_id: caseData.id,
        smart_goal: planForm.smart_goal,
        actions: planForm.actions
          .filter((a) => a.action.trim() !== '')
          .map((a) => ({
            action: a.action,
            target: a.target || undefined,
            checkpoint_at: a.checkpoint_at || undefined,
          })),
      });
      setPlanOpen(false);
      setPlanForm(EMPTY_PLAN);
      await refreshAfterAction();
    } catch {
      setFormError('提交改进计划失败');
    } finally {
      setSubmitting(false);
    }
  }

  // 提交审批
  async function submitApproval(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!workflow) return;
    setSubmitting(true);
    setFormError(null);
    try {
      const planId =
        readExtra<string>(workflow as unknown as Record<string, unknown>, 'plan_id') ??
        workflow.id;
      const payload = { comment: approvalForm.comment };
      if (approvalForm.decision === 'approve') {
        await api.workflows.approvePlan(planId, payload);
      } else {
        await api.workflows.rejectPlan(planId, payload);
      }
      setApprovalOpen(false);
      setApprovalForm(EMPTY_APPROVAL);
      await refreshAfterAction();
    } catch {
      setFormError('审批操作失败');
    } finally {
      setSubmitting(false);
    }
  }

  // 提交次月复核
  async function submitReview(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!caseData) return;
    setSubmitting(true);
    setFormError(null);
    try {
      await api.cases.review(caseData.id, {
        attainment: reviewForm.attainment,
        signal_cleared: reviewForm.signal_cleared,
        comment: reviewForm.comment,
      });
      setReviewOpen(false);
      setReviewForm(EMPTY_REVIEW);
      await refreshAfterAction();
    } catch {
      setFormError('次月复核操作失败');
    } finally {
      setSubmitting(false);
    }
  }

  // 提交检查点更新
  async function submitCheckpoint(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!workflow) return;
    setSubmitting(true);
    setFormError(null);
    try {
      await api.workflows.checkpoint(workflow.id, {
        action: checkpointForm.action,
        actual: checkpointForm.actual,
        note: checkpointForm.note,
      });
      setCheckpointOpen(false);
      setCheckpointForm(EMPTY_CHECKPOINT);
      await refreshAfterAction();
    } catch {
      setFormError('更新进展失败');
    } finally {
      setSubmitting(false);
    }
  }

  // M4 提交人工标注
  async function submitManualLabel(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!caseData) return;
    setSubmitting(true);
    setFormError(null);
    try {
      const payload: ManualLabelRequest = {
        color: manualLabelForm.color,
        note: manualLabelForm.note || undefined,
        signal_id: manualLabelForm.signal_id || undefined,
      };
      await api.cases.manualLabel(caseData.id, payload);
      setManualLabelOpen(false);
      setManualLabelForm(EMPTY_MANUAL_LABEL);
      await refreshAfterAction();
    } catch {
      setFormError('提交人工标注失败');
    } finally {
      setSubmitting(false);
    }
  }

  // V2.0 提交反馈（反馈路径第一级）
  async function submitFeedback() {
    if (!workflow) return;
    setSubmitting(true);
    setFormError(null);
    try {
      // 反馈后推进工作流状态
      await api.workflows.checkpoint(workflow.id, {
        action: 'FEEDBACK',
        note: '已提交反馈',
      });
      setFeedbackOpen(false);
      await refreshAfterAction();
    } catch {
      setFormError('提交反馈失败');
    } finally {
      setSubmitting(false);
    }
  }

  // V2.0 升级
  async function handleEscalate() {
    if (!workflow) return;
    setSubmitting(true);
    setFormError(null);
    try {
      await api.workflows.escalate(workflow.id, { reason: '手动升级' });
      await refreshAfterAction();
    } catch {
      setFormError('升级操作失败');
    } finally {
      setSubmitting(false);
    }
  }

  // V2.0 催办
  async function handleUrge() {
    if (!workflow) return;
    setSubmitting(true);
    setFormError(null);
    try {
      await api.workflows.checkpoint(workflow.id, {
        action: 'URGE',
        note: '催办提醒',
      });
      await refreshAfterAction();
    } catch {
      setFormError('催办操作失败');
    } finally {
      setSubmitting(false);
    }
  }

  // V2.0 归档
  async function handleArchive() {
    if (!workflow) return;
    setSubmitting(true);
    setFormError(null);
    try {
      await api.workflows.archive(workflow.id);
      setArchiveConfirmOpen(false);
      await refreshAfterAction();
    } catch {
      setFormError('归档操作失败');
    } finally {
      setSubmitting(false);
    }
  }

  // 主体快照字段列表
  const snapshotFields = useMemo<{ label: string; value: string }[]>(() => {
    if (!caseData) return [];
    const extra = caseData as unknown as Record<string, unknown>;
    const fields: { label: string; value: string }[] = [
      { label: 'case_code', value: caseData.case_code ?? '—' },
      { label: 'subject_id', value: caseData.subject_id },
      { label: 'run_id', value: caseData.run_id },
      { label: 'status', value: caseData.status },
      {
        label: 'period',
        value: readExtra<string>(extra, 'period') ?? '—',
      },
      {
        label: 'report_template',
        value: caseData.report_template ?? '—',
      },
      {
        label: 'published_at',
        value: caseData.published_at
          ? new Date(caseData.published_at).toLocaleString()
          : '—',
      },
    ];
    return fields;
  }, [caseData]);

  // 加载态
  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton variant="text" lines={1} />
        <Skeleton variant="card" height={120} />
        <Skeleton variant="card" height={200} />
      </div>
    );
  }

  // 错误态
  if (error || !caseData) {
    return (
      <div className="space-y-4">
        <button
          type="button"
          onClick={() => navigate('/cases')}
          className="inline-flex items-center gap-1 text-sm text-slate-600 hover:text-slate-800"
        >
          <ArrowLeft className="h-4 w-4" />
          {'诊断卡列表'}
        </button>
        <div className="px-4 py-3 bg-red-50 border border-red-200 rounded-md text-sm text-red-700">
          {error ?? '诊断卡不存在'}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title={
          <span className="inline-flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={() => navigate('/cases')}
              className="inline-flex items-center gap-1 text-sm font-normal text-slate-500 hover:text-slate-900"
            >
              <ArrowLeft className="h-4 w-4" />
              诊断卡列表
            </button>
            <span className="text-slate-300">/</span>
            <span className="inline-flex items-center gap-2 font-mono text-lg text-slate-950">
              <FileText className="h-5 w-5 text-slate-500" />
              {caseData.case_code ?? caseData.id}
            </span>
            <span
              className={`text-xs px-2 py-0.5 border rounded-full font-normal ${statusBadgeClass(
                caseData.status
              )}`}
            >
              {caseData.status}
            </span>
            {caseColor && <ColorBadge color={caseColor} size="sm" />}
          </span>
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <CaseExplainerButton caseId={caseData.id} projectVersionId={selectedProjectId ?? undefined} label="AI 解释" />
            {selectedProjectId && (
              <span className="text-xs text-slate-500 bg-panel border border-subtle rounded-md px-2 py-1">
                {schema?.project_type ?? selectedProjectId}
              </span>
            )}
            <button
              type="button"
              onClick={() => void fetchAll()}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs text-slate-700 bg-card border border-subtle rounded-lg hover:bg-slate-50 transition"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              刷新
            </button>
          </div>
        }
      />

      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        className="space-y-4"
      >
        {/* Tab 切换栏 */}
        <div className="bg-white rounded-lg border border-slate-200 shadow-sm">
          <div className="flex items-center gap-1 px-2 border-b border-slate-200 overflow-x-auto">
            {[
              {
                key: 'overview',
                label: '基础',
                desc: '头部/快照/信号/跨域',
                icon: <FileText className="h-4 w-4" />,
              },
              {
                key: 'evidence',
                label: '证据',
                desc: '证据包',
                icon: <FileText className="h-4 w-4" />,
              },
              {
                key: 'workflow',
                label: '工作流',
                desc: '节点+操作',
                icon: <History className="h-4 w-4" />,
              },
              {
                key: 'comparison',
                label: '双轨对照',
                desc: '人工vs系统',
                icon: <Scale className="h-4 w-4" />,
              },
              {
                key: 'audit',
                label: '审计',
                desc: '历史与链路',
                icon: <ShieldCheck className="h-4 w-4" />,
              },
              {
                key: 'report',
                label: '报告',
                desc: '八段结构化',
                icon: <FileText className="h-4 w-4" />,
              },
            ].map((tab) => {
              const active = detailTab === tab.key;
              return (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => setDetailTab(tab.key as typeof detailTab)}
                  className={`relative flex items-center gap-1.5 px-3 py-2.5 text-sm whitespace-nowrap transition-colors ${
                    active
                      ? 'text-blue-600'
                      : 'text-slate-500 hover:text-slate-800'
                  }`}
                >
                  {tab.icon}
                  <span className="font-medium">{tab.label}</span>
                  <span className="text-2xs text-slate-400 hidden md:inline">
                    {tab.desc}
                  </span>
                  {active && (
                    <span className="absolute bottom-0 left-2 right-2 h-0.5 bg-blue-600 rounded-t" />
                  )}
                </button>
              );
            })}
          </div>
        </div>

        {/* Tab 1 基础：头部信息 + 主体快照 + 信号汇总 + 跨域发现 */}
        {detailTab === 'overview' && (
          <div className="space-y-4">
            <Section title="诊断卡详情" icon={FileText}>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
                <DataField label="subject_id" value={caseData.subject_id} mono />
                <DataField
                  label="period"
                  value={
                    readExtra<string>(
                      caseData as unknown as Record<string, unknown>,
                      'period'
                    ) ?? '—'
                  }
                  mono
                />
                <DataField label="run_id" value={caseData.run_id} mono />
                <DataField
                  label="创建时间"
                  value={
                    caseData.created_at
                      ? new Date(caseData.created_at).toLocaleString()
                      : '—'
                  }
                />
                <DataField
                  label="更新时间"
                  value={
                    caseData.updated_at
                      ? new Date(caseData.updated_at).toLocaleString()
                      : '—'
                  }
                />
                <DataField
                  label="published_at"
                  value={
                    caseData.published_at
                      ? new Date(caseData.published_at).toLocaleString()
                      : '—'
                  }
                />
              </div>
            </Section>

            {/* 动态诊断结果区域（根据项目 Schema 渲染） */}
            {schema?.fields && schema.fields.length > 0 && (
              <Section title="诊断结果" icon={Target}>
                <div className="grid grid-cols-2 md:grid-cols-3 gap-x-6 gap-y-2">
                  {schema.fields.map((field) => {
                    const extra = caseData as unknown as Record<string, unknown>;
                    const raw = extra[field.name];
                    let displayValue: string = '—';
                    if (raw !== undefined && raw !== null) {
                      if (field.format === 'percent' && typeof raw === 'number') {
                        displayValue = `${(raw * 100).toFixed(1)}%`;
                      } else if (field.format === 'score' && typeof raw === 'number') {
                        displayValue = raw.toFixed(1);
                      } else {
                        displayValue = String(raw);
                      }
                    }
                    return (
                      <div key={field.name} className="flex items-start gap-2 py-1 text-sm border-b border-slate-50">
                        <span className="text-slate-500 w-36 shrink-0 text-xs">{field.label}</span>
                        <span className="text-slate-800 break-all font-mono text-xs">{displayValue}</span>
                      </div>
                    );
                  })}
                </div>
              </Section>
            )}

            <Section title="主体快照" icon={Target}>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-1">
                {snapshotFields.map((f) => (
                  <div
                    key={f.label}
                    className="flex items-start gap-3 py-1 text-sm border-b border-slate-50"
                  >
                    <span className="text-slate-500 w-32 shrink-0">{f.label}</span>
                    <span
                      className={`text-slate-800 break-all ${
                        f.label.includes('_id') || f.label === 'run_id'
                          ? 'font-mono text-xs'
                          : ''
                      }`}
                    >
                      {f.value}
                    </span>
                  </div>
                ))}
              </div>
            </Section>

            <Section title="信号汇总" icon={FileText}>
              {signalsByDomain.size === 0 ? (
                <Empty text="暂无信号" />
              ) : (
                <div className="space-y-3">
                  {Array.from(signalsByDomain.entries()).map(([domain, list]) => (
                    <div key={domain}>
                      <div className="text-xs font-medium text-slate-500 mb-1.5">
                        {domain} · {list.length}
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {list.map((s) => (
                          <div
                            key={s.id}
                            className="inline-flex items-center gap-2 bg-slate-50 border border-slate-200 rounded-md px-2.5 py-1.5"
                          >
                            <ColorBadge color={s.color} size="sm" showLabel={false} />
                            {s.classification && (
                              <span className="text-xs text-slate-700">
                                {s.classification}
                              </span>
                            )}
                            {s.response_level && (
                              <span
                                className={`text-2xs px-1.5 py-0.5 border rounded-full ${
                                  RESPONSE_LEVEL_STYLES[s.response_level]
                                }`}
                              >
                                {s.response_level}
                              </span>
                            )}
                            {s.severity && (
                              <span className="text-2xs text-slate-400">
                                {s.severity}
                              </span>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Section>

            <Section title="跨域发现" icon={Target}>
              {findings.length === 0 ? (
                <Empty text="暂无跨域发现" />
              ) : (
                <div className="space-y-2">
                  {findings.map((f) => (
                    <div
                      key={f.id}
                      className="bg-slate-50 border border-slate-200 rounded-md p-3"
                    >
                      <div className="text-sm text-slate-700 mb-2">
                        {f.hypothesis ?? f.finding_type ?? f.id}
                      </div>
                      <div className="flex items-center gap-3">
                        <div className="flex-1 h-1.5 bg-slate-200 rounded-full overflow-hidden">
                          <div
                            className="h-full bg-blue-500 rounded-full"
                            style={{
                              width: `${Math.min(100, Math.max(0, f.confidence))}%`,
                            }}
                          />
                        </div>
                        <span className="text-xs text-slate-500 tabular-nums w-12 text-right">
                          {f.confidence.toFixed(1)}%
                        </span>
                        {f.lag && (
                          <span className="text-xs text-slate-400">lag: {f.lag}</span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Section>
          </div>
        )}

        {/* Tab 2 证据：证据包 */}
        {detailTab === 'evidence' && (
          <Section title="证据包" icon={FileText}>
            {evidence ? (
              <EvidencePanel evidence={evidence} defaultExpanded />
            ) : (
              <Empty text="暂无证据包" />
            )}
          </Section>
        )}

        {/* Tab 3 工作流：工作流 + 操作按钮 */}
        {detailTab === 'workflow' && (
          <div className="space-y-4">
            <Section title="工作流" icon={History}>
              {workflow ? (
                <WorkflowTimeline
                  currentState={workflow.state}
                  slaDeadline={workflow.sla_deadline}
                  escalated={workflow.escalated === 1}
                />
              ) : (
                <Empty text="暂无工作流信息" />
              )}
            </Section>

            <Section title="操作" icon={ShieldCheck}>
              <div className="flex items-center gap-2 flex-wrap">
                {isPublished && (
                  <span className="inline-flex items-center gap-1 text-xs text-blue-700 bg-blue-50 border border-blue-200 rounded-md px-2.5 py-1.5">
                    <Check className="h-3.5 w-3.5" />
                    {'发布'}
                  </span>
                )}
                {canAppeal && (
                  <button
                    type="button"
                    onClick={() => {
                      setAppealForm(EMPTY_APPEAL);
                      setFormError(null);
                      setAppealOpen(true);
                    }}
                    className="inline-flex items-center gap-1 text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-md px-2.5 py-1.5 hover:bg-amber-100 transition"
                  >
                    <Gavel className="h-3.5 w-3.5" />
                    {'申诉'}
                  </button>
                )}
                {canCreatePlan && (
                  <button
                    type="button"
                    onClick={() => {
                      setPlanForm(EMPTY_PLAN);
                      setFormError(null);
                      setPlanOpen(true);
                    }}
                    className="inline-flex items-center gap-1 text-xs text-white bg-blue-600 border border-blue-600 rounded-md px-2.5 py-1.5 hover:bg-blue-700 transition"
                  >
                    <Target className="h-3.5 w-3.5" />
                    {'改进计划'}
                  </button>
                )}
                {canApprove && (
                  <button
                    type="button"
                    onClick={() => {
                      setApprovalForm(EMPTY_APPROVAL);
                      setFormError(null);
                      setApprovalOpen(true);
                    }}
                    className="inline-flex items-center gap-1 text-xs text-white bg-green-600 border border-green-600 rounded-md px-2.5 py-1.5 hover:bg-green-700 transition"
                  >
                    <Check className="h-3.5 w-3.5" />
                    {'批准'}
                  </button>
                )}
                {canCheckpoint && (
                  <button
                    type="button"
                    onClick={() => {
                      setCheckpointForm(EMPTY_CHECKPOINT);
                      setFormError(null);
                      setCheckpointOpen(true);
                    }}
                    className="inline-flex items-center gap-1 text-xs text-slate-700 bg-white border border-slate-300 rounded-md px-2.5 py-1.5 hover:bg-slate-50 transition"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    {'检查点'}
                  </button>
                )}
                {canReview && (
                  <button
                    type="button"
                    onClick={() => {
                      setReviewForm(EMPTY_REVIEW);
                      setFormError(null);
                      setReviewOpen(true);
                    }}
                    className="inline-flex items-center gap-1 text-xs text-white bg-indigo-600 border border-indigo-600 rounded-md px-2.5 py-1.5 hover:bg-indigo-700 transition"
                  >
                    <ShieldCheck className="h-3.5 w-3.5" />
                    {'复核'}
                  </button>
                )}
                {canManualLabel && (
                  <button
                    type="button"
                    onClick={() => {
                      setManualLabelForm({
                        color: comparison?.system_color ?? caseColor ?? 'GREEN',
                        note: comparison?.manual_note ?? '',
                        signal_id: null,
                      });
                      setFormError(null);
                      setManualLabelOpen(true);
                    }}
                    className="inline-flex items-center gap-1 text-xs text-white bg-purple-600 border border-purple-600 rounded-md px-2.5 py-1.5 hover:bg-purple-700 transition"
                  >
                    <Target className="h-3.5 w-3.5" />
                    人工标注
                  </button>
                )}
                {/* V2.0 新增操作按钮 */}
                {canFeedback && (
                  <button
                    type="button"
                    onClick={() => {
                      setFormError(null);
                      setFeedbackOpen(true);
                    }}
                    className="inline-flex items-center gap-1 text-xs text-cyan-700 bg-cyan-50 border border-cyan-200 rounded-md px-2.5 py-1.5 hover:bg-cyan-100 transition"
                  >
                    <MessageSquare className="h-3.5 w-3.5" />
                    反馈
                  </button>
                )}
                {canEscalate && (
                  <button
                    type="button"
                    onClick={handleEscalate}
                    disabled={submitting}
                    className="inline-flex items-center gap-1 text-xs text-red-700 bg-red-50 border border-red-200 rounded-md px-2.5 py-1.5 hover:bg-red-100 transition disabled:opacity-50"
                  >
                    <ArrowUpRight className="h-3.5 w-3.5" />
                    升级
                  </button>
                )}
                {canUrge && (
                  <button
                    type="button"
                    onClick={handleUrge}
                    disabled={submitting}
                    className="inline-flex items-center gap-1 text-xs text-yellow-700 bg-yellow-50 border border-yellow-200 rounded-md px-2.5 py-1.5 hover:bg-yellow-100 transition disabled:opacity-50"
                  >
                    <Bell className="h-3.5 w-3.5" />
                    催办
                  </button>
                )}
                {canArchive && (
                  <button
                    type="button"
                    onClick={() => {
                      setFormError(null);
                      setArchiveConfirmOpen(true);
                    }}
                    className="inline-flex items-center gap-1 text-xs text-slate-700 bg-white border border-slate-300 rounded-md px-2.5 py-1.5 hover:bg-slate-50 transition"
                  >
                    <Archive className="h-3.5 w-3.5" />
                    归档
                  </button>
                )}
                {!isPublished &&
                  !canAppeal &&
                  !canCreatePlan &&
                  !canApprove &&
                  !canCheckpoint &&
                  !canReview &&
                  !canManualLabel &&
                  !canFeedback &&
                  !canEscalate &&
                  !canUrge &&
                  !canArchive && <Empty text="当前状态暂无可执行操作" />}
              </div>
            </Section>
          </div>
        )}

        {/* Tab 4 双轨对照 */}
        {detailTab === 'comparison' && (
          <Section title="M4 双轨对照（人工 vs 系统）" icon={Scale}>
            {!comparison ? (
              <Empty text="暂无双轨对照数据" />
            ) : (
              <div className="space-y-3">
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  <div className="bg-slate-50 border border-slate-200 rounded-md p-3">
                    <div className="text-xs text-slate-500 mb-1">系统灯色</div>
                    <div className="flex items-center gap-2">
                      {comparison.system_color ? (
                        <ColorBadge color={comparison.system_color} size="sm" />
                      ) : (
                        <span className="text-slate-400 text-sm">—</span>
                      )}
                    </div>
                  </div>
                  <div className="bg-slate-50 border border-slate-200 rounded-md p-3">
                    <div className="text-xs text-slate-500 mb-1">人工灯色</div>
                    <div className="flex items-center gap-2">
                      {comparison.manual_color ? (
                        <ColorBadge color={comparison.manual_color} size="sm" />
                      ) : (
                        <span className="text-slate-400 text-sm">未标注</span>
                      )}
                      {comparison.manual_decided_by && (
                        <span className="text-xs text-slate-500">
                          {comparison.manual_decided_by}
                        </span>
                      )}
                    </div>
                  </div>
                  <div
                    className={`border rounded-md p-3 ${
                      comparison.agreement
                        ? 'bg-emerald-50 border-emerald-200'
                        : 'bg-orange-50 border-orange-200'
                    }`}
                  >
                    <div className="text-xs text-slate-500 mb-1">一致性</div>
                    <div
                      className={`text-sm font-semibold ${
                        comparison.agreement
                          ? 'text-emerald-700'
                          : 'text-orange-700'
                      }`}
                    >
                      {comparison.manual_color
                        ? comparison.agreement
                          ? '一致'
                          : '不一致'
                        : '待标注'}
                    </div>
                  </div>
                </div>
                {comparison.manual_note && (
                  <div className="px-3 py-2 bg-slate-50 border border-slate-200 rounded-md text-xs text-slate-700">
                    <span className="text-slate-500">专家备注：</span>
                    {comparison.manual_note}
                  </div>
                )}
                {comparison.signals.length > 0 && (
                  <div className="overflow-x-auto">
                    <table className="min-w-full text-xs border border-slate-200 rounded-md">
                      <thead className="bg-slate-50">
                        <tr>
                          <th className="px-3 py-2 text-left text-slate-600 font-medium">
                            signal_id
                          </th>
                          <th className="px-3 py-2 text-left text-slate-600 font-medium">
                            domain
                          </th>
                          <th className="px-3 py-2 text-center text-slate-600 font-medium">
                            系统
                          </th>
                          <th className="px-3 py-2 text-center text-slate-600 font-medium">
                            人工
                          </th>
                          <th className="px-3 py-2 text-center text-slate-600 font-medium">
                            一致
                          </th>
                          <th className="px-3 py-2 text-left text-slate-600 font-medium">
                            备注
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {comparison.signals.map((sg) => (
                          <tr key={sg.signal_id} className="hover:bg-slate-50">
                            <td className="px-3 py-2 font-mono text-slate-700 truncate max-w-[120px]">
                              {sg.signal_id}
                            </td>
                            <td className="px-3 py-2 text-slate-700">{sg.domain}</td>
                            <td className="px-3 py-2 text-center">
                              {sg.system_color ? (
                                <ColorBadge
                                  color={sg.system_color}
                                  size="sm"
                                  showLabel={false}
                                />
                              ) : (
                                <span className="text-slate-400">—</span>
                              )}
                            </td>
                            <td className="px-3 py-2 text-center">
                              {sg.manual_color ? (
                                <ColorBadge
                                  color={sg.manual_color}
                                  size="sm"
                                  showLabel={false}
                                />
                              ) : (
                                <span className="text-slate-400">—</span>
                              )}
                            </td>
                            <td className="px-3 py-2 text-center">
                              {sg.agreement === null ? (
                                <span className="text-slate-400">—</span>
                              ) : sg.agreement ? (
                                <Check className="h-3.5 w-3.5 text-emerald-600 mx-auto" />
                              ) : (
                                <X className="h-3.5 w-3.5 text-orange-600 mx-auto" />
                              )}
                            </td>
                            <td className="px-3 py-2 text-slate-600 max-w-[200px] truncate">
                              {sg.manual_note ?? '—'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </Section>
        )}

        {/* Tab 6 审计：历史记录 */}
        {detailTab === 'audit' && (
          <Section title="历史记录" icon={ShieldCheck}>
            {auditEvents.length === 0 ? (
              <Empty text="暂无审计事件" />
            ) : (
              <div className="space-y-1.5">
                {auditEvents.map((ev) => (
                  <div
                    key={ev.id}
                    className="flex items-center gap-3 py-1.5 text-xs border-b border-slate-50"
                  >
                    <span className="text-slate-400 w-40 shrink-0 tabular-nums">
                      {ev.occurred_at
                        ? new Date(ev.occurred_at).toLocaleString()
                        : '—'}
                    </span>
                    <span className="text-slate-700 font-mono w-32 shrink-0 truncate">
                      {ev.event_type ?? '—'}
                    </span>
                    <span className="text-slate-600 w-24 shrink-0 truncate">
                      {ev.actor ?? '—'}
                    </span>
                    <span className="text-slate-600 flex-1 truncate">
                      {ev.action ?? '—'}
                      {ev.reason ? ` · ${ev.reason}` : ''}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </Section>
        )}

        {/* Tab 7 报告：八段结构化报告（v3.2） */}
        {detailTab === 'report' && caseId && <ReportSectionView caseId={caseId} />}
      </motion.div>

      {/* 申诉 Modal */}
      {appealOpen && (
        <Modal title="申诉" onClose={() => setAppealOpen(false)}>
          <form onSubmit={submitAppeal} className="space-y-4">
            {formError && <FormError text={formError} />}
            <Field label="申诉理由" required>
              <textarea
                required
                rows={3}
                value={appealForm.reason}
                onChange={(e) =>
                  setAppealForm((f) => ({ ...f, reason: e.target.value }))
                }
                className={INPUT_CLS}
              />
            </Field>
            <Field label="证据补充">
              <textarea
                rows={3}
                value={appealForm.evidence}
                onChange={(e) =>
                  setAppealForm((f) => ({ ...f, evidence: e.target.value }))
                }
                className={INPUT_CLS}
                placeholder="可填写证据说明或链接"
              />
            </Field>
            <ModalActions
              loading={submitting}
              onCancel={() => setAppealOpen(false)}
              submitLabel="确认"
            />
          </form>
        </Modal>
      )}

      {/* 改进计划 Modal */}
      {planOpen && (
        <Modal title="改进计划" onClose={() => setPlanOpen(false)}>
          <form onSubmit={submitPlan} className="space-y-4">
            {formError && <FormError text={formError} />}
            <Field label="SMART 目标" required>
              <textarea
                required
                rows={2}
                value={planForm.smart_goal}
                onChange={(e) =>
                  setPlanForm((f) => ({ ...f, smart_goal: e.target.value }))
                }
                className={INPUT_CLS}
              />
            </Field>
            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="text-xs font-medium text-slate-600">
                  改进动作
                </label>
                <button
                  type="button"
                  onClick={() =>
                    setPlanForm((f) => ({
                      ...f,
                      actions: [
                        ...f.actions,
                        { action: '', target: '', checkpoint_at: '' },
                      ],
                    }))
                  }
                  className="inline-flex items-center gap-1 text-xs text-blue-600 hover:text-blue-700"
                >
                  <Plus className="h-3 w-3" />
                  添加
                </button>
              </div>
              <div className="space-y-2">
                {planForm.actions.map((a, idx) => (
                  <div
                    key={idx}
                    className="flex items-start gap-2 bg-slate-50 border border-slate-200 rounded-md p-2"
                  >
                    <div className="flex-1 space-y-2">
                      <input
                        type="text"
                        placeholder="动作描述"
                        value={a.action}
                        onChange={(e) =>
                          setPlanForm((f) => ({
                            ...f,
                            actions: f.actions.map((x, i) =>
                              i === idx ? { ...x, action: e.target.value } : x
                            ),
                          }))
                        }
                        className={INPUT_CLS}
                      />
                      <div className="grid grid-cols-2 gap-2">
                        <input
                          type="text"
                          placeholder="目标值"
                          value={a.target}
                          onChange={(e) =>
                            setPlanForm((f) => ({
                              ...f,
                              actions: f.actions.map((x, i) =>
                                i === idx ? { ...x, target: e.target.value } : x
                              ),
                            }))
                          }
                          className={INPUT_CLS}
                        />
                        <input
                          type="date"
                          value={a.checkpoint_at}
                          onChange={(e) =>
                            setPlanForm((f) => ({
                              ...f,
                              actions: f.actions.map((x, i) =>
                                i === idx
                                  ? { ...x, checkpoint_at: e.target.value }
                                  : x
                              ),
                            }))
                          }
                          className={INPUT_CLS}
                        />
                      </div>
                    </div>
                    {planForm.actions.length > 1 && (
                      <button
                        type="button"
                        onClick={() =>
                          setPlanForm((f) => ({
                            ...f,
                            actions: f.actions.filter((_, i) => i !== idx),
                          }))
                        }
                        className="text-slate-400 hover:text-red-500 mt-1"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
            <ModalActions
              loading={submitting}
              onCancel={() => setPlanOpen(false)}
              submitLabel="确认"
            />
          </form>
        </Modal>
      )}

      {/* 审批 Modal */}
      {approvalOpen && (
        <Modal title="批准" onClose={() => setApprovalOpen(false)}>
          <form onSubmit={submitApproval} className="space-y-4">
            {formError && <FormError text={formError} />}
            <Field label="决定" required>
              <div className="flex items-center gap-3">
                <label className="inline-flex items-center gap-1.5 text-sm text-slate-700">
                  <input
                    type="radio"
                    name="approval-decision"
                    checked={approvalForm.decision === 'approve'}
                    onChange={() =>
                      setApprovalForm((f) => ({ ...f, decision: 'approve' }))
                    }
                  />
                  {'批准'}
                </label>
                <label className="inline-flex items-center gap-1.5 text-sm text-slate-700">
                  <input
                    type="radio"
                    name="approval-decision"
                    checked={approvalForm.decision === 'reject'}
                    onChange={() =>
                      setApprovalForm((f) => ({ ...f, decision: 'reject' }))
                    }
                  />
                  {'驳回'}
                </label>
              </div>
            </Field>
            <Field label="审批意见">
              <textarea
                rows={3}
                value={approvalForm.comment}
                onChange={(e) =>
                  setApprovalForm((f) => ({ ...f, comment: e.target.value }))
                }
                className={INPUT_CLS}
              />
            </Field>
            <ModalActions
              loading={submitting}
              onCancel={() => setApprovalOpen(false)}
              submitLabel="确认"
            />
          </form>
        </Modal>
      )}

      {/* 次月复核 Modal */}
      {reviewOpen && (
        <Modal title="复核" onClose={() => setReviewOpen(false)}>
          <form onSubmit={submitReview} className="space-y-4">
            {formError && <FormError text={formError} />}
            <Field label="达成度 (%)">
              <input
                type="number"
                min={0}
                max={100}
                value={reviewForm.attainment}
                onChange={(e) =>
                  setReviewForm((f) => ({
                    ...f,
                    attainment: Number(e.target.value),
                  }))
                }
                className={INPUT_CLS}
              />
            </Field>
            <Field label="信号是否清除">
              <label className="inline-flex items-center gap-1.5 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={reviewForm.signal_cleared}
                  onChange={(e) =>
                    setReviewForm((f) => ({
                      ...f,
                      signal_cleared: e.target.checked,
                    }))
                  }
                />
                已清除
              </label>
            </Field>
            <Field label="次月复核意见">
              <textarea
                rows={3}
                value={reviewForm.comment}
                onChange={(e) =>
                  setReviewForm((f) => ({ ...f, comment: e.target.value }))
                }
                className={INPUT_CLS}
              />
            </Field>
            <ModalActions
              loading={submitting}
              onCancel={() => setReviewOpen(false)}
              submitLabel="确认"
            />
          </form>
        </Modal>
      )}

      {/* 检查点 Modal */}
      {checkpointOpen && (
        <Modal
          title="检查点"
          onClose={() => setCheckpointOpen(false)}
        >
          <form onSubmit={submitCheckpoint} className="space-y-4">
            {formError && <FormError text={formError} />}
            <Field label="动作" required>
              <input
                type="text"
                required
                value={checkpointForm.action}
                onChange={(e) =>
                  setCheckpointForm((f) => ({ ...f, action: e.target.value }))
                }
                className={INPUT_CLS}
              />
            </Field>
            <Field label="实际值">
              <input
                type="text"
                value={checkpointForm.actual}
                onChange={(e) =>
                  setCheckpointForm((f) => ({ ...f, actual: e.target.value }))
                }
                className={INPUT_CLS}
              />
            </Field>
            <Field label="备注">
              <textarea
                rows={2}
                value={checkpointForm.note}
                onChange={(e) =>
                  setCheckpointForm((f) => ({ ...f, note: e.target.value }))
                }
                className={INPUT_CLS}
              />
            </Field>
            <ModalActions
              loading={submitting}
              onCancel={() => setCheckpointOpen(false)}
              submitLabel="确认"
            />
          </form>
        </Modal>
      )}

      {/* M4 人工标注 Modal */}
      {manualLabelOpen && (
        <Modal
          title="M4 人工标注"
          onClose={() => setManualLabelOpen(false)}
        >
          <form onSubmit={submitManualLabel} className="space-y-4">
            {formError && <FormError text={formError} />}
            <div className="px-3 py-2 bg-purple-50 border border-purple-200 rounded-md text-xs text-purple-700">
              双轨人工对照：请专家基于业务实际判定该 case 的灯色，与系统结果对比用于准确率统计。
            </div>
            <Field label="人工灯色" required>
              <div className="grid grid-cols-4 gap-2">
                {COLOR_OPTIONS.map((opt) => {
                  const active = manualLabelForm.color === opt.value;
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() =>
                        setManualLabelForm((f) => ({ ...f, color: opt.value }))
                      }
                      className={`flex items-center justify-center gap-1.5 px-3 py-2 text-sm border rounded-md transition ${
                        active
                          ? `${opt.activeCls} ring-2 ring-offset-1 ring-purple-400`
                          : 'bg-white border-slate-300 text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      <span
                        className={`inline-block h-2.5 w-2.5 rounded-full ${
                          active ? 'bg-white' : opt.dotCls
                        }`}
                      />
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            </Field>
            <Field label="标注备注">
              <textarea
                rows={3}
                value={manualLabelForm.note}
                onChange={(e) =>
                  setManualLabelForm((f) => ({ ...f, note: e.target.value }))
                }
                className={INPUT_CLS}
                placeholder="可填写专家判定依据、证据说明或与系统差异原因"
              />
            </Field>
            <ModalActions
              loading={submitting}
              onCancel={() => setManualLabelOpen(false)}
              submitLabel="确认"
            />
          </form>
        </Modal>
      )}

      {/* V2.0 反馈 Modal */}
      {feedbackOpen && (
        <Modal
          title="提交反馈"
          onClose={() => setFeedbackOpen(false)}
        >
          <form onSubmit={(e) => { e.preventDefault(); void submitFeedback(); }} className="space-y-4">
            {formError && <FormError text={formError} />}
            <div className="px-3 py-2 bg-cyan-50 border border-cyan-200 rounded-md text-xs text-cyan-700">
              反馈将在诊断日后2天内提交。包含：申诉(可选) + 原因说明(必填) + 补充材料(可选)。
              提交后将推进工作流至下一状态。
            </div>
            <ModalActions
              loading={submitting}
              onCancel={() => setFeedbackOpen(false)}
              submitLabel="确认提交反馈"
            />
          </form>
        </Modal>
      )}

      {/* V2.0 归档确认 Modal */}
      {archiveConfirmOpen && (
        <Modal
          title="确认归档"
          onClose={() => setArchiveConfirmOpen(false)}
        >
          <form onSubmit={(e) => { e.preventDefault(); void handleArchive(); }} className="space-y-4">
            {formError && <FormError text={formError} />}
            <div className="px-3 py-2 bg-slate-50 border border-slate-200 rounded-md text-sm text-slate-700">
              确认将此诊断卡归档？归档后将结束当前工作流。
            </div>
            <ModalActions
              loading={submitting}
              onCancel={() => setArchiveConfirmOpen(false)}
              submitLabel="确认归档"
            />
          </form>
        </Modal>
      )}
    </div>
  );
}

// ===== 通用小组件 =====

const INPUT_CLS =
  'w-full px-3 py-2 text-sm border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent';

function Section({
  title,
  icon: Icon,
  children,
}: {
  title: string;
  icon: LucideIcon;
  children: ReactNode;
}) {
  return (
    <section className="bg-white rounded-lg border border-slate-200 shadow-sm p-4">
      <div className="flex items-center gap-2 mb-3">
        <Icon className="h-4 w-4 text-slate-500" />
        <h2 className="text-sm font-medium text-slate-700">{title}</h2>
      </div>
      {children}
    </section>
  );
}

function Field({
  label,
  required,
  children,
}: {
  label: string;
  required?: boolean;
  children: ReactNode;
}) {
  return (
    <div>
      <label className="block text-xs font-medium text-slate-600 mb-1">
        {label}
        {required && <span className="text-red-500 ml-0.5">*</span>}
      </label>
      {children}
    </div>
  );
}

function DataField({
  label,
  value,
  mono,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div>
      <div className="text-xs text-slate-500 mb-0.5">{label}</div>
      <div className={`text-sm text-slate-800 ${mono ? 'font-mono' : ''}`}>
        {value}
      </div>
    </div>
  );
}

function Empty({ text }: { text: string }) {
  return <div className="text-sm text-slate-400 py-2">{text}</div>;
}

function FormError({ text }: { text: string }) {
  return (
    <div className="px-3 py-2 bg-red-50 border border-red-200 rounded-md text-xs text-red-700">
      {text}
    </div>
  );
}


function ModalActions({
  loading,
  onCancel,
  submitLabel,
}: {
  loading: boolean;
  onCancel: () => void;
  submitLabel: string;
}) {
  return (
    <div className="flex items-center justify-end gap-2 pt-2">
      <button
        type="button"
        onClick={onCancel}
        className="px-3 py-1.5 text-sm text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 transition"
      >
        {'取消'}
      </button>
      <button
        type="submit"
        disabled={loading}
        className="px-3 py-1.5 text-sm text-white bg-blue-600 hover:bg-blue-700 disabled:bg-slate-300 rounded-md transition"
      >
        {loading ? '加载中' : submitLabel}
      </button>
    </div>
  );
}
