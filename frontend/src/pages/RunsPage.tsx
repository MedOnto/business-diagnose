import { Modal } from '@/components/Modal';
import { PageHeader } from '@/components/layout/PageHeader';
// 集团业务诊断 - 诊断运行页
// 运行列表 + 发起运行 + 进度条 + SSE 实时进度
import {
  Fragment,
  useCallback,
  useState,
  useRef,
  type FormEvent,
  type ReactNode,
} from 'react';
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import {
  ChevronDown,
  ChevronRight,
  Plus,
  RotateCw,
  Activity,
} from 'lucide-react';
import { api } from '@/services/api';
import { Skeleton } from '@/components/Skeleton';
import { PermissionGate } from '@/components/PermissionGate';
import { SSEConnection } from '@/components/SSEConnection';
import { ReportNarratorButton } from '@/components/advisor';
import type { DiagnosticRun, SSEEvent } from '@/types';

// 运行状态徽章
function statusBadgeClass(status: string): string {
  switch (status) {
    case 'COMPLETED':
      return 'bg-green-50 text-green-700 border-green-200';
    case 'RUNNING':
      return 'bg-blue-50 text-blue-700 border-blue-200';
    case 'FAILED':
      return 'bg-red-50 text-red-700 border-red-200';
    case 'PENDING':
    default:
      return 'bg-slate-100 text-slate-600 border-slate-200';
  }
}

// 进度条颜色
function progressColor(progress: number, status: string): string {
  if (status === 'FAILED') return 'bg-red-500';
  if (status === 'COMPLETED') return 'bg-green-500';
  if (status === 'RUNNING') return 'bg-blue-500';
  if (progress > 0) return 'bg-amber-400';
  return 'bg-slate-300';
}

// 发起运行表单
interface StartRunForm {
  project_version_id: string;
  period: string;
  scope_id: string;
}

const EMPTY_RUN_FORM: StartRunForm = {
  project_version_id: '',
  period: '',
  scope_id: '',
};

export default function RunsPage() {
  const queryClient = useQueryClient();
  const [page, setPage] = useState(1);
  const RUNS_SIZE = 20;
  const [actionError, setActionError] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ['runs', 'list', page],
    queryFn: () => api.runs.list({ page, size: RUNS_SIZE }),
    placeholderData: keepPreviousData,
  });
  const runs = query.data?.items ?? [];
  const total = query.data?.total ?? 0;
  const loading = query.isPending;
  const error = actionError ?? (query.isError ? '加载诊断运行列表失败，请稍后重试' : null);

  // 展开行
  const [expandedId, setExpandedId] = useState<string | null>(null);

  // 发起运行 Modal
  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState<StartRunForm>(EMPTY_RUN_FORM);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const pendingSubmission = useRef<{ params: string; key: string } | null>(null);

  // 拉取单个 run 详情（展开时使用）
  const refreshRun = useCallback(async (id: string) => {
    try {
      const updated = await api.runs.get(id);
      queryClient.setQueryData<{ items: DiagnosticRun[]; total: number }>(['runs', 'list', page], (prev) => {
        if (!prev) return prev;
        return { ...prev, items: prev.items.map((r) => (r.id === id ? updated : r)) };
      });
    } catch {
      // 静默失败：不阻断 SSE 推送
    }
  }, [page, queryClient]);

  // SSE 事件回调：收到事件后刷新对应 run 状态
  function handleSSEEvent(runId: string) {
    void refreshRun(runId);
  }

  // 切换展开行
  function toggleExpand(run: DiagnosticRun) {
    setExpandedId((prev) => (prev === run.id ? null : run.id));
  }

  // 重试运行
  async function handleRetry(run: DiagnosticRun) {
    setActionError(null);
    try {
      await api.runs.retry(run.id);
      await queryClient.invalidateQueries({ queryKey: ['runs', 'list'] });
    } catch {
      setActionError('重试运行失败');
    }
  }

  // 提交发起运行
  async function submitRun(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setFormError(null);
    try {
      const payload = {
        project_version_id: form.project_version_id.trim(),
        period: form.period,
        scope_id: form.scope_id.trim() || undefined,
      };
      const params = JSON.stringify(payload);
      if (pendingSubmission.current?.params !== params) {
        pendingSubmission.current = { params, key: Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("") };
      }
      await api.runs.create({ ...payload, idempotency_key: pendingSubmission.current.key });
      pendingSubmission.current = null;
      setCreateOpen(false);
      setForm(EMPTY_RUN_FORM);
      await queryClient.invalidateQueries({ queryKey: ['runs', 'list'] });
    } catch {
      setFormError('提交未确认。请检查项目版本、月份和范围，或使用相同参数再次提交。');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="诊断运行"
        description="运行列表"
        actions={
          <PermissionGate perm="run:start">
            <button
              type="button"
              onClick={() => setCreateOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-3 py-1.5 text-sm text-white transition hover:opacity-95"
            >
              <Plus className="h-4 w-4" />
              发起运行
            </button>
          </PermissionGate>
        }
      />

      {/* 错误提示 */}
      {error && (
        <div className="px-4 py-3 bg-red-50 border border-red-200 rounded-md text-sm text-red-700">
          {error}
        </div>
      )}

      {/* 运行表格 */}
      {loading ? (
        <Skeleton variant="card" height={320} />
      ) : (
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          className="surface-card overflow-hidden"
        >
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200">
              <thead className="bg-slate-50">
                <tr>
                  <Th className="w-10" />
                  <Th>ID</Th>
                  <Th>项目版本</Th>
                  <Th>周期</Th>
                  <Th>状态</Th>
                  <Th>进度</Th>
                  <Th>开始时间</Th>
                  <Th>完成时间</Th>
                  <Th className="text-right">操作</Th>
                </tr>
              </thead>
              <tbody className="bg-white divide-y divide-slate-100">
                {runs.length === 0 ? (
                  <tr>
                    <td
                      colSpan={9}
                      className="px-4 py-8 text-center text-sm text-slate-400"
                    >
                      暂无数据
                    </td>
                  </tr>
                ) : (
                  runs.map((r) => {
                    const expanded = expandedId === r.id;
                    return (
                      <Fragment key={r.id}>
                        <tr className="hover:bg-slate-50">
                          <Td>
                            <button
                              type="button"
                              onClick={() => toggleExpand(r)}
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
                              {r.id}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs text-slate-600 font-mono">
                              {r.project_version_id}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs text-slate-600">
                              {r.period}
                            </span>
                          </Td>
                          <Td>
                            <span
                              className={`text-xs px-2 py-0.5 border rounded-full ${statusBadgeClass(
                                r.status
                              )}`}
                            >
                              {r.status}
                            </span>
                            {(r.error_msg || r.result_reason) && (
                              <div className="mt-1 max-w-xs text-xs text-slate-600">
                                {r.error_msg || r.result_reason}
                              </div>
                            )}
                          </Td>
                          <Td>
                            <div className="flex items-center gap-2 min-w-32">
                              <div className="flex-1 h-1.5 bg-slate-200 rounded-full overflow-hidden">
                                <div
                                  className={`h-full ${progressColor(
                                    r.progress,
                                    r.status
                                  )} rounded-full transition-all`}
                                  style={{
                                    width: `${Math.min(
                                      100,
                                      Math.max(0, r.progress)
                                    )}%`,
                                  }}
                                />
                              </div>
                              <span className="text-xs text-slate-500 tabular-nums">
                                {r.progress}%
                              </span>
                            </div>
                          </Td>
                          <Td>
                            <span className="text-xs text-slate-500">
                              {r.started_at
                                ? new Date(r.started_at).toLocaleString()
                                : '—'}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs text-slate-500">
                              {r.completed_at
                                ? new Date(r.completed_at).toLocaleString()
                                : '—'}
                            </span>
                          </Td>
                          <Td>
                            <div className="flex items-center justify-end gap-2">
                              {r.status === 'COMPLETED' && (
                                <ReportNarratorButton
                                  runId={r.id}
                                  projectVersionId={r.project_version_id}
                                  period={r.period}
                                  label="AI 解读"
                                />
                              )}
                              {r.status === 'FAILED' && (
                                <button
                                  type="button"
                                  onClick={() => void handleRetry(r)}
                                  className="inline-flex items-center gap-1 text-xs text-amber-700 hover:text-amber-800 transition"
                                >
                                  <RotateCw className="h-3.5 w-3.5" />
                                  重试
                                </button>
                              )}
                            </div>
                          </Td>
                        </tr>
                        {expanded && (
                          <tr className="bg-slate-50/50">
                            <td />
                            <td colSpan={8} className="px-4 py-3">
                              <RunSSEPanel
                                runId={r.id}
                                onEvent={() => handleSSEEvent(r.id)}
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
      {!loading && total > RUNS_SIZE && (
        <div className="flex items-center justify-between text-sm text-slate-500">
          <span>共 {total} 条 · 第 {page}/{Math.max(1, Math.ceil(total / RUNS_SIZE))} 页</span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage(page - 1)}
              className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40 hover:bg-slate-50"
            >
              上一页
            </button>
            <button
              type="button"
              disabled={page >= Math.ceil(total / RUNS_SIZE)}
              onClick={() => setPage(page + 1)}
              className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40 hover:bg-slate-50"
            >
              下一页
            </button>
          </div>
        </div>
      )}

      {/* 发起运行 Modal */}
      {createOpen && (
        <Modal
          title="发起诊断运行"
          onClose={() => setCreateOpen(false)}
        >
          <form onSubmit={submitRun} className="space-y-4">
            {formError && (
              <div className="px-3 py-2 bg-red-50 border border-red-200 rounded-md text-xs text-red-700">
                {formError}
              </div>
            )}
            <Field label="项目版本 ID (project_version_id)" required>
              <input
                type="text"
                required
                value={form.project_version_id}
                onChange={(e) =>
                  setForm((f) => ({ ...f, project_version_id: e.target.value }))
                }
                className={INPUT_CLS}
                placeholder="例如 PV-2025-Q3-001"
              />
            </Field>
            <Field label="周期 (period)" required>
              <input
                type="text"
                pattern="[0-9]{4}-(0[1-9]|1[0-2]|Q[1-4])"
                required
                value={form.period}
                onChange={(e) =>
                  setForm((f) => ({ ...f, period: e.target.value }))
                }
                className={INPUT_CLS}
                placeholder="2026-07"
              />
            </Field>
            <Field label="范围 ID (scope_id)">
              <input
                type="text"
                value={form.scope_id}
                onChange={(e) =>
                  setForm((f) => ({ ...f, scope_id: e.target.value }))
                }
                className={INPUT_CLS}
                placeholder="留空则全量运行"
              />
            </Field>
            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="px-3 py-1.5 text-sm text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 transition"
              >
                取消
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="px-3 py-1.5 text-sm text-white bg-blue-600 hover:bg-blue-700 disabled:bg-slate-300 rounded-md transition"
              >
                {submitting ? '加载中' : '确认'}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}

// ===== SSE 实时进度面板 =====
interface RunSSEPanelProps {
  runId: string;
  onEvent?: () => void;
}

function RunSSEPanel({ runId, onEvent }: RunSSEPanelProps) {
  const url = api.stream.urlForRun(runId);
  const [lastEvent, setLastEvent] = useState<SSEEvent | null>(null);

  return (
    <SSEConnection
      url={url}
      onEvent={(evt) => {
        setLastEvent(evt);
        onEvent?.();
      }}
    >
      {(status, events) => (
        <div className="bg-white border border-slate-200 rounded-md p-3">
          <div className="flex items-center gap-2 mb-3">
            <Activity className="h-4 w-4 text-slate-500" />
            <span className="text-sm font-medium text-slate-700">
              实时进度
            </span>
            <span className="text-xs text-slate-400">run: {runId}</span>
          </div>

          {/* 最近事件 */}
          {lastEvent && (
            <div className="mb-3 p-2 bg-slate-50 rounded text-xs">
              <div className="flex items-center gap-2 mb-1">
                <span className="text-slate-400">最近事件：</span>
                <span className="font-mono text-slate-700">
                  {lastEvent.eventType}
                </span>
                {lastEvent.occurredAt && (
                  <span className="text-slate-400">
                    {new Date(lastEvent.occurredAt).toLocaleString()}
                  </span>
                )}
              </div>
              {lastEvent.summary !== undefined && (
                <pre className="text-slate-600 font-mono whitespace-pre-wrap break-all">
                  {JSON.stringify(lastEvent.summary, null, 2)}
                </pre>
              )}
            </div>
          )}

          {/* 事件流列表 */}
          <div>
            <div className="text-xs text-slate-500 mb-1">
              事件流 · {events.length} 条
              {status === 'connecting' && '（连接中...）'}
              {status === 'error' && '（连接失败，重试中...）'}
            </div>
            <div className="max-h-48 overflow-y-auto space-y-1">
              {events.length === 0 ? (
                <div className="text-xs text-slate-400 py-2">
                  暂无数据
                </div>
              ) : (
                events
                  .slice(-20)
                  .reverse()
                  .map((evt, idx) => (
                    <div
                      key={evt.eventId ?? idx}
                      className="flex items-center gap-2 p-1.5 bg-slate-50 rounded text-xs"
                    >
                      <span className="font-mono text-slate-700 shrink-0">
                        {evt.eventType}
                      </span>
                      {evt.occurredAt && (
                        <span className="text-slate-400 ml-auto shrink-0">
                          {new Date(evt.occurredAt).toLocaleTimeString()}
                        </span>
                      )}
                    </div>
                  ))
              )}
            </div>
          </div>
        </div>
      )}
    </SSEConnection>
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

