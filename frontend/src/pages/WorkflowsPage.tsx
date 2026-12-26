import { Modal } from '@/components/Modal';
// 集团业务诊断 - 工作流管理页
// 按 workflow_id 查询 + 最近 case 的工作流聚合 + 状态筛选 + 升级/审批 Modal
import {
  Fragment,
  useCallback,
  useEffect,
  useMemo,
  useState,
  type FormEvent,
  type ReactNode,
} from 'react';
import { motion } from 'framer-motion';
import {
  ChevronDown,
  ChevronRight,
  Search,
  TrendingUp,
} from 'lucide-react';
import { api } from '@/services/api';
import { PermissionGate } from '@/components/PermissionGate';
import { Skeleton } from '@/components/Skeleton';
import { WorkflowTimeline } from '@/components/WorkflowTimeline';
import { SlaCountdown } from '@/components/SlaCountdown';
import type { WorkflowInstance, WorkflowState } from '@/types';

// 状态筛选选项
type StateFilter = 'ALL' | WorkflowState;
const STATE_FILTERS: StateFilter[] = [
  'ALL',
  'DRAFT',
  'DATA_READY',
  'PUBLISHED',
  'APPROVAL_PENDING',
  'IN_PROGRESS',
  'REVIEW_PENDING',
  'CLOSED',
  'ESCALATED',
];

// 状态徽章样式
function stateBadgeClass(state: string): string {
  switch (state) {
    case 'DRAFT':
      return 'bg-slate-100 text-slate-600 border-slate-200';
    case 'DATA_READY':
    case 'IN_PROGRESS':
      return 'bg-blue-50 text-blue-700 border-blue-200';
    case 'PUBLISHED':
    case 'CLOSED':
      return 'bg-green-50 text-green-700 border-green-200';
    case 'APPROVAL_PENDING':
      return 'bg-yellow-50 text-yellow-700 border-yellow-200';
    case 'REVIEW_PENDING':
      return 'bg-purple-50 text-purple-700 border-purple-200';
    case 'ESCALATED':
      return 'bg-red-50 text-red-700 border-red-200';
    default:
      return 'bg-slate-50 text-slate-600 border-slate-200';
  }
}

// 模板来源徽章样式（多项目支撑 2026-07-25）
function templateSourceBadgeClass(source: string | undefined): string {
  switch (source) {
    case 'project':
      return 'bg-indigo-50 text-indigo-700 border-indigo-200';
    case 'global':
      return 'bg-sky-50 text-sky-700 border-sky-200';
    case 'hardcoded_fallback':
    default:
      return 'bg-slate-50 text-slate-500 border-slate-200';
  }
}

function templateSourceLabel(source: string | undefined): string {
  switch (source) {
    case 'project':
      return '项目模板';
    case 'global':
      return '全局默认';
    case 'hardcoded_fallback':
    default:
      return '兜底';
  }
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

// 升级表单
interface EscalateForm {
  reason_code: string;
  target_role: string;
}

// 审批表单
interface ApprovalForm {
  decision: 'approve' | 'reject';
  comment: string;
}

const ROLES = [
  'admin',
  'management',
  'region_manager',
  'district_manager',
  'representative',
  'analyst',
  'compliance',
  'auditor',
  'data_owner',
];

export default function WorkflowsPage() {
  const [workflows, setWorkflows] = useState<WorkflowInstance[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [stateFilter, setStateFilter] = useState<StateFilter>('ALL');

  // 查询输入
  const [queryId, setQueryId] = useState('');

  // 展开行
  const [expandedId, setExpandedId] = useState<string | null>(null);

  // Modal
  const [escalateTarget, setEscalateTarget] = useState<WorkflowInstance | null>(null);
  const [approvalTarget, setApprovalTarget] = useState<WorkflowInstance | null>(null);
  const [escalateForm, setEscalateForm] = useState<EscalateForm>({
    reason_code: '',
    target_role: 'management',
  });
  const [approvalForm, setApprovalForm] = useState<ApprovalForm>({
    decision: 'approve',
    comment: '',
  });
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // 拉取最近 case 的 workflow（通过 case.list + 每个 case 的 workflow_id）
  const fetchRecent = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const casesRes = await api.cases.list({ page: 1, size: 50 });
      const cases = casesRes.items;
      // 从每个 case 读取 workflow_id 扩展字段
      const wfIds = cases
        .map((c) => readExtra<string>(c as unknown as Record<string, unknown>, 'workflow_id'))
        .filter((id): id is string => Boolean(id))
        .slice(0, 10);
      const results = await Promise.allSettled(
        wfIds.map((id) => api.workflows.get(id))
      );
      const wfs: WorkflowInstance[] = [];
      results.forEach((r) => {
        if (r.status === 'fulfilled') wfs.push(r.value);
      });
      setWorkflows(wfs);
    } catch {
      setError('加载工作流列表失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchRecent();
  }, [fetchRecent]);

  // 按 workflow_id 查询
  async function handleQuery(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const id = queryId.trim();
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const wf = await api.workflows.get(id);
      setWorkflows((prev) => {
        // 去重插入
        const filtered = prev.filter((w) => w.id !== wf.id);
        return [wf, ...filtered];
      });
    } catch {
      setError(`查询工作流 ${id} 失败`);
    } finally {
      setLoading(false);
    }
  }

  // 客户端状态筛选
  const filteredWorkflows = useMemo(() => {
    if (stateFilter === 'ALL') return workflows;
    return workflows.filter((w) => w.state === stateFilter);
  }, [workflows, stateFilter]);

  // 切换展开
  function toggleExpand(wf: WorkflowInstance) {
    setExpandedId((prev) => (prev === wf.id ? null : wf.id));
  }

  // 提交升级
  async function submitEscalate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!escalateTarget) return;
    setSubmitting(true);
    setFormError(null);
    try {
      await api.workflows.escalate(escalateTarget.id, {
        reason_code: escalateForm.reason_code,
        target_role: escalateForm.target_role,
      });
      setEscalateTarget(null);
      setEscalateForm({ reason_code: '', target_role: 'management' });
      await fetchRecent();
    } catch {
      setFormError('升级操作失败');
    } finally {
      setSubmitting(false);
    }
  }

  // 提交审批
  async function submitApproval(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!approvalTarget) return;
    setSubmitting(true);
    setFormError(null);
    try {
      const planId =
        readExtra<string>(
          approvalTarget as unknown as Record<string, unknown>,
          'plan_id'
        ) ?? approvalTarget.id;
      const payload = { comment: approvalForm.comment };
      if (approvalForm.decision === 'approve') {
        await api.workflows.approvePlan(planId, payload);
      } else {
        await api.workflows.rejectPlan(planId, payload);
      }
      setApprovalTarget(null);
      setApprovalForm({ decision: 'approve', comment: '' });
      await fetchRecent();
    } catch {
      setFormError('审批操作失败');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-4">
      {/* 标题 */}
      <div>
        <h1 className="text-xl font-semibold text-slate-800">
          {'工作流'}
        </h1>
        <p className="text-sm text-slate-500 mt-0.5">
          {'工作流列表'}
        </p>
      </div>

      {/* 查询框 */}
      <form onSubmit={handleQuery} className="flex items-center gap-2">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={queryId}
            onChange={(e) => setQueryId(e.target.value)}
            placeholder="输入 workflow_id 查询"
            className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          />
        </div>
        <button
          type="submit"
          className="inline-flex items-center gap-1 px-3 py-2 text-sm text-white bg-blue-600 hover:bg-blue-700 rounded-md transition"
        >
          <Search className="h-4 w-4" />
          {'搜索'}
        </button>
        <button
          type="button"
          onClick={() => void fetchRecent()}
          className="inline-flex items-center gap-1 px-3 py-2 text-sm text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 transition"
        >
          {'刷新'}
        </button>
      </form>

      {/* 状态筛选 */}
      <div className="flex items-center gap-1.5 flex-wrap">
        {STATE_FILTERS.map((s) => {
          const active = stateFilter === s;
          return (
            <button
              key={s}
              type="button"
              onClick={() => setStateFilter(s)}
              className={`px-3 py-1 text-xs border rounded-md transition ${
                active
                  ? 'bg-slate-800 text-white border-slate-800'
                  : 'bg-white text-slate-600 border-slate-300 hover:bg-slate-50'
              }`}
            >
              {s === 'ALL' ? '全部' : s}
            </button>
          );
        })}
      </div>

      {/* 错误提示 */}
      {error && (
        <div className="px-4 py-3 bg-red-50 border border-red-200 rounded-md text-sm text-red-700">
          {error}
        </div>
      )}

      {/* 工作流表格 */}
      {loading ? (
        <Skeleton variant="card" height={320} />
      ) : (
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-white rounded-lg border border-slate-200 shadow-sm overflow-hidden"
        >
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200">
              <thead className="bg-slate-50">
                <tr>
                  <Th className="w-10" />
                  <Th>ID</Th>
                  <Th>case_id</Th>
                  <Th>flow_type</Th>
                  <Th>模板来源</Th>
                  <Th>{'状态'}</Th>
                  <Th>SLA</Th>
                  <Th>升级</Th>
                  <Th className="text-right">{'操作'}</Th>
                </tr>
              </thead>
              <tbody className="bg-white divide-y divide-slate-100">
                {filteredWorkflows.length === 0 ? (
                  <tr>
                    <td
                      colSpan={9}
                      className="px-4 py-8 text-center text-sm text-slate-400"
                    >
                      {'暂无数据'}
                    </td>
                  </tr>
                ) : (
                  filteredWorkflows.map((wf) => {
                    const expanded = expandedId === wf.id;
                    const escalated = wf.escalated === 1;
                    const templateSource = readExtra<string>(
                      wf as unknown as Record<string, unknown>,
                      'template_source'
                    );
                    return (
                      <Fragment key={wf.id}>
                        <tr className="hover:bg-slate-50">
                          <Td>
                            <button
                              type="button"
                              onClick={() => toggleExpand(wf)}
                              className="text-slate-400 hover:text-slate-600"
                            >
                              {expanded ? (
                                <ChevronDown className="h-4 w-4" />
                              ) : (
                                <ChevronRight className="h-4 w-4" />
                              )}
                            </button>
                          </Td>
                          <Td>
                            <span className="font-mono text-xs text-slate-700">
                              {wf.id}
                            </span>
                          </Td>
                          <Td>
                            <span className="font-mono text-xs text-slate-600">
                              {wf.case_id}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs text-slate-600">
                              {wf.flow_type ?? '—'}
                            </span>
                          </Td>
                          <Td>
                            <span
                              title={String(
                                readExtra<string>(
                                  wf as unknown as Record<string, unknown>,
                                  'template_code'
                                ) ?? ''
                              )}
                              className={`text-xs px-2 py-0.5 border rounded-full ${templateSourceBadgeClass(templateSource)}`}
                            >
                              {templateSourceLabel(templateSource)}
                            </span>
                          </Td>
                          <Td>
                            <span
                              className={`text-xs px-2 py-0.5 border rounded-full ${stateBadgeClass(
                                wf.state
                              )}`}
                            >
                              {wf.state}
                            </span>
                          </Td>
                          <Td>
                            {wf.sla_deadline ? (
                              <SlaCountdown dueAt={wf.sla_deadline} size="sm" prefix="剩 " />
                            ) : (
                              <span className="text-xs text-slate-400">—</span>
                            )}
                          </Td>
                          <Td>
                            {escalated ? (
                              <span className="inline-flex items-center gap-1 text-xs text-red-700 bg-red-50 border border-red-200 rounded-full px-1.5 py-0.5">
                                <TrendingUp className="h-3 w-3" />
                                升级
                              </span>
                            ) : (
                              <span className="text-xs text-slate-400">—</span>
                            )}
                          </Td>
                          <Td>
                            <div className="flex items-center justify-end gap-2">
                              {wf.state === 'APPROVAL_PENDING' && (
                                <PermissionGate perm="plan:approve">
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setApprovalTarget(wf);
                                      setApprovalForm({
                                        decision: 'approve',
                                        comment: '',
                                      });
                                      setFormError(null);
                                    }}
                                    className="inline-flex items-center gap-1 text-xs text-green-700 hover:text-green-800 transition"
                                  >
                                    {'批准'}
                                  </button>
                                </PermissionGate>
                              )}
                              <PermissionGate perm="workflow:escalate">
                                <button
                                  type="button"
                                  onClick={() => {
                                    setEscalateTarget(wf);
                                    setEscalateForm({
                                      reason_code: '',
                                      target_role: 'management',
                                    });
                                    setFormError(null);
                                  }}
                                  className="inline-flex items-center gap-1 text-xs text-red-700 hover:text-red-800 transition"
                                >
                                  <TrendingUp className="h-3.5 w-3.5" />
                                  {'升级'}
                                </button>
                              </PermissionGate>
                            </div>
                          </Td>
                        </tr>
                        {expanded && (
                          <tr className="bg-slate-50/50">
                            <td />
                            <td colSpan={8} className="px-4 py-3">
                              <WorkflowTimeline
                                currentState={wf.state}
                                slaDeadline={wf.sla_deadline}
                                escalated={wf.escalated === 1}
                              />
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </motion.div>
      )}

      {/* 升级 Modal */}
      {escalateTarget && (
        <Modal
          title="升级"
          onClose={() => setEscalateTarget(null)}
        >
          <form onSubmit={submitEscalate} className="space-y-4">
            {formError && (
              <div className="px-3 py-2 bg-red-50 border border-red-200 rounded-md text-xs text-red-700">
                {formError}
              </div>
            )}
            <div className="text-xs text-slate-500">
              workflow: <span className="font-mono">{escalateTarget.id}</span>
            </div>
            <Field label="升级原因代码" required>
              <input
                type="text"
                required
                value={escalateForm.reason_code}
                onChange={(e) =>
                  setEscalateForm((f) => ({ ...f, reason_code: e.target.value }))
                }
                className={INPUT_CLS}
                placeholder="例如 SLA_BREACH / DATA_MISSING"
              />
            </Field>
            <Field label="升级目标角色" required>
              <select
                value={escalateForm.target_role}
                onChange={(e) =>
                  setEscalateForm((f) => ({ ...f, target_role: e.target.value }))
                }
                className={INPUT_CLS}
              >
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </Field>
            <ModalActions
              loading={submitting}
              onCancel={() => setEscalateTarget(null)}
              submitLabel="确认"
            />
          </form>
        </Modal>
      )}

      {/* 审批 Modal */}
      {approvalTarget && (
        <Modal
          title="批准"
          onClose={() => setApprovalTarget(null)}
        >
          <form onSubmit={submitApproval} className="space-y-4">
            {formError && (
              <div className="px-3 py-2 bg-red-50 border border-red-200 rounded-md text-xs text-red-700">
                {formError}
              </div>
            )}
            <div className="text-xs text-slate-500">
              workflow: <span className="font-mono">{approvalTarget.id}</span>
            </div>
            <Field label="决定" required>
              <div className="flex items-center gap-3">
                <label className="inline-flex items-center gap-1.5 text-sm text-slate-700">
                  <input
                    type="radio"
                    name="wf-approval-decision"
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
                    name="wf-approval-decision"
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
              onCancel={() => setApprovalTarget(null)}
              submitLabel="确认"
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

function Th({
  children,
  className = '',
}: {
  children?: ReactNode;
  className?: string;
}) {
  return (
    <th
      scope="col"
      className={`px-4 py-3 text-left text-xs font-medium text-slate-500 uppercase tracking-wider ${className}`}
    >
      {children}
    </th>
  );
}

function Td({
  children,
  className = '',
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <td className={`px-4 py-3 text-sm text-slate-700 ${className}`}>{children}</td>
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
