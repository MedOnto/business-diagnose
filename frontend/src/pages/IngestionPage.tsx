import { Modal } from '@/components/Modal';
// 集团业务诊断 - 数据批次页
// 批次列表 + 登记批次 + 质量校验
import {
  Fragment,
  useCallback,
  useEffect,
  useState,
  type FormEvent,
  type ReactNode,
} from 'react';
import { motion } from 'framer-motion';
import { Plus, ShieldCheck, AlertTriangle, AlertCircle } from 'lucide-react';
import { api } from '@/services/api';
import { Skeleton } from '@/components/Skeleton';
import type { IngestionBatch } from '@/types';

// 校验结果（API 返回 score + decision，扩展展示 issue_count/details）
interface ValidationResult {
  score: number;
  decision: string;
  issue_count?: number;
  details?: string;
  checked_at?: string;
}

// 批次状态徽章
function statusBadgeClass(status: string): string {
  switch (status) {
    case 'VALIDATED':
      return 'bg-green-50 text-green-700 border-green-200';
    case 'RECEIVED':
      return 'bg-blue-50 text-blue-700 border-blue-200';
    case 'FAILED':
      return 'bg-red-50 text-red-700 border-red-200';
    case 'REGISTERED':
    default:
      return 'bg-slate-100 text-slate-600 border-slate-200';
  }
}

// 决策徽章
function decisionBadgeClass(decision: string): string {
  switch (decision) {
    case 'PASS':
      return 'bg-green-50 text-green-700 border-green-200';
    case 'WARN':
      return 'bg-yellow-50 text-yellow-700 border-yellow-200';
    case 'FAIL':
    default:
      return 'bg-red-50 text-red-700 border-red-200';
  }
}

// 决策图标
function DecisionIcon({ decision }: { decision: string }) {
  switch (decision) {
    case 'PASS':
      return <ShieldCheck className="h-4 w-4 text-green-600" />;
    case 'WARN':
      return <AlertCircle className="h-4 w-4 text-yellow-600" />;
    case 'FAIL':
    default:
      return <AlertTriangle className="h-4 w-4 text-red-600" />;
  }
}

// 登记批次表单
interface CreateBatchForm {
  contract_id: string;
  period: string;
  checksum: string;
  row_count: number;
}

const EMPTY_BATCH_FORM: CreateBatchForm = {
  contract_id: '',
  period: '',
  checksum: '',
  row_count: 0,
};

const INGESTION_SIZE = 20;

export default function IngestionPage() {
  const [batches, setBatches] = useState<IngestionBatch[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);

  // 登记批次 Modal
  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState<CreateBatchForm>(EMPTY_BATCH_FORM);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // 校验结果面板：batch_id -> result
  const [validateResults, setValidateResults] = useState<
    Record<string, ValidationResult>
  >({});
  const [validatingId, setValidatingId] = useState<string | null>(null);

  // 拉取批次列表
  const fetchBatches = useCallback(async (pageNum = 1) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.ingestion.list({ page: pageNum, size: INGESTION_SIZE });
      setBatches(res.items ?? []);
      setTotal(res.total ?? 0);
      setPage(pageNum);
    } catch {
      setError('加载数据批次列表失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchBatches();
  }, [fetchBatches]);

  // 打开登记批次
  function openCreate() {
    setForm(EMPTY_BATCH_FORM);
    setFormError(null);
    setCreateOpen(true);
  }

  // 提交登记批次
  async function submitBatch(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setFormError(null);
    try {
      await api.ingestion.create({
        contract_id: form.contract_id,
        period: form.period,
        checksum: form.checksum || undefined,
        row_count: Number(form.row_count) || 0,
      });
      setCreateOpen(false);
      await fetchBatches();
    } catch {
      setFormError('登记批次失败');
    } finally {
      setSubmitting(false);
    }
  }

  // 执行质量校验
  async function handleValidate(batch: IngestionBatch) {
    setValidatingId(batch.id);
    try {
      const res = (await api.ingestion.validate(batch.id)) as ValidationResult;
      setValidateResults((prev) => ({ ...prev, [batch.id]: res }));
    } catch {
      setError('质量校验失败');
    } finally {
      setValidatingId(null);
    }
  }

  return (
    <div className="space-y-4">
      {/* 标题 */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-slate-800">
            数据采集
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            数据批次
          </p>
        </div>
        <button
          type="button"
          onClick={openCreate}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm text-white bg-blue-600 hover:bg-blue-700 rounded-md transition"
        >
          <Plus className="h-4 w-4" />
          登记批次
        </button>
      </div>

      {/* 错误提示 */}
      {error && (
        <div className="px-4 py-3 bg-red-50 border border-red-200 rounded-md text-sm text-red-700">
          {error}
        </div>
      )}

      {/* 批次表格 */}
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
                  <Th>ID</Th>
                  <Th>合同 ID</Th>
                  <Th>周期</Th>
                  <Th>行数</Th>
                  <Th>状态</Th>
                  <Th>接入时间</Th>
                  <Th className="text-right">操作</Th>
                </tr>
              </thead>
              <tbody className="bg-white divide-y divide-slate-100">
                {batches.length === 0 ? (
                  <tr>
                    <td
                      colSpan={7}
                      className="px-4 py-8 text-center text-sm text-slate-400"
                    >
                      暂无数据
                    </td>
                  </tr>
                ) : (
                  batches.map((b) => {
                    const result = validateResults[b.id];
                    const validating = validatingId === b.id;
                    return (
                      <Fragment key={b.id}>
                        <tr className="hover:bg-slate-50">
                          <Td>
                            <span className="font-mono text-xs text-slate-700">
                              {b.id}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs text-slate-700 font-mono">
                              {b.contract_id}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs text-slate-600">
                              {b.period}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs text-slate-600 tabular-nums">
                              {b.row_count ?? '—'}
                            </span>
                          </Td>
                          <Td>
                            <span
                              className={`text-xs px-2 py-0.5 border rounded-full ${statusBadgeClass(
                                b.status
                              )}`}
                            >
                              {b.status}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs text-slate-500">
                              {b.ingested_at
                                ? new Date(b.ingested_at).toLocaleString()
                                : '—'}
                            </span>
                          </Td>
                          <Td>
                            <div className="flex items-center justify-end">
                              <button
                                type="button"
                                onClick={() => void handleValidate(b)}
                                disabled={validating}
                                className="inline-flex items-center gap-1 text-xs text-blue-600 hover:text-blue-700 disabled:opacity-50 transition"
                              >
                                <ShieldCheck className="h-3.5 w-3.5" />
                                {validating
                                  ? '加载中'
                                  : '质量校验'}
                              </button>
                            </div>
                          </Td>
                        </tr>
                        {result && (
                          <tr className="bg-slate-50/50">
                            <td colSpan={7} className="px-4 py-3">
                              <div className="bg-white border border-slate-200 rounded-md p-3">
                                <div className="flex items-center gap-2 mb-2">
                                  <DecisionIcon decision={result.decision} />
                                  <span className="text-sm font-medium text-slate-700">
                                    得分
                                  </span>
                                  <span
                                    className={`text-xs px-2 py-0.5 border rounded-full ${decisionBadgeClass(
                                      result.decision
                                    )}`}
                                  >
                                    {result.decision}
                                  </span>
                                </div>
                                <div className="grid grid-cols-3 gap-3 text-xs">
                                  <div>
                                    <div className="text-slate-400">
                                      得分
                                    </div>
                                    <div className="text-slate-700 font-mono tabular-nums">
                                      {result.score.toFixed(2)}
                                    </div>
                                  </div>
                                  <div>
                                    <div className="text-slate-400">问题数</div>
                                    <div className="text-slate-700 font-mono tabular-nums">
                                      {result.issue_count ?? '—'}
                                    </div>
                                  </div>
                                  <div>
                                    <div className="text-slate-400">
                                      决策
                                    </div>
                                    <div className="text-slate-700">
                                      {result.decision}
                                    </div>
                                  </div>
                                </div>
                                {result.details && (
                                  <div className="mt-2 pt-2 border-t border-slate-100">
                                    <div className="text-xs text-slate-400 mb-1">
                                      详情
                                    </div>
                                    <pre className="text-xs text-slate-600 whitespace-pre-wrap break-all">
                                      {typeof result.details === 'string'
                                        ? result.details
                                        : JSON.stringify(result.details, null, 2)}
                                    </pre>
                                  </div>
                                )}
                                {result.checked_at && (
                                  <div className="mt-2 text-xs text-slate-400">
                                    校验时间：{result.checked_at}
                                  </div>
                                )}
                              </div>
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

      {/* 分页 */}
      {!loading && total > INGESTION_SIZE && (
        <div className="flex items-center justify-between text-sm text-slate-500">
          <span>
            共 {total} 条 · 第 {page}/
            {Math.max(1, Math.ceil(total / INGESTION_SIZE))} 页
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => void fetchBatches(page - 1)}
              className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40 hover:bg-slate-50"
            >
              上一页
            </button>
            <button
              type="button"
              disabled={page >= Math.ceil(total / INGESTION_SIZE)}
              onClick={() => void fetchBatches(page + 1)}
              className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40 hover:bg-slate-50"
            >
              下一页
            </button>
          </div>
        </div>
      )}

      {/* 登记批次 Modal */}
      {createOpen && (
        <Modal title="登记批次" onClose={() => setCreateOpen(false)}>
          <form onSubmit={submitBatch} className="space-y-4">
            {formError && (
              <div className="px-3 py-2 bg-red-50 border border-red-200 rounded-md text-xs text-red-700">
                {formError}
              </div>
            )}
            <Field label="合同 ID (contract_id)" required>
              <input
                type="text"
                required
                value={form.contract_id}
                onChange={(e) =>
                  setForm((f) => ({ ...f, contract_id: e.target.value }))
                }
                className={INPUT_CLS}
                placeholder="CONTRACT-2025-Q3"
              />
            </Field>
            <Field label="周期 (period)" required>
              <input
                type="text"
                required
                value={form.period}
                onChange={(e) =>
                  setForm((f) => ({ ...f, period: e.target.value }))
                }
                className={INPUT_CLS}
                placeholder="2025-Q3"
              />
            </Field>
            <Field label="校验和 (checksum)">
              <input
                type="text"
                value={form.checksum}
                onChange={(e) =>
                  setForm((f) => ({ ...f, checksum: e.target.value }))
                }
                className={`${INPUT_CLS} font-mono`}
                placeholder="sha256:"
              />
            </Field>
            <Field label="行数 (row_count)" required>
              <input
                type="number"
                required
                min={0}
                value={form.row_count}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    row_count: Number(e.target.value) || 0,
                  }))
                }
                className={INPUT_CLS}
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

// ===== 通用小组件 =====

const INPUT_CLS =
  'w-full px-3 py-2 text-sm border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent';

function Th({
  children,
  className = '',
}: {
  children: ReactNode;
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

