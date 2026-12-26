// 集团业务诊断 - 指标管理页
// 指标列表 + 按 domain 筛选 + 点击行展开血缘
import {
  Fragment,
  useCallback,
  useEffect,
  useState,
  type ReactNode,
} from 'react';
import { motion } from 'framer-motion';
import { ChevronDown, ChevronRight, GitFork } from 'lucide-react';
import { api } from '@/services/api';
import { Skeleton } from '@/components/Skeleton';
import { MetricAdvisorButton } from '@/components/advisor';
import type { MetricDefinition, MetricSnapshot } from '@/types';

// 域筛选选项
const DOMAINS = ['ALL', 'D1', 'D2', 'D4', 'D5', 'ENT'] as const;
type DomainFilter = (typeof DOMAINS)[number];

export default function MetricsPage() {
  const [metrics, setMetrics] = useState<MetricDefinition[]>([]);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const METRICS_SIZE = 20;
  const [domainFilter, setDomainFilter] = useState<DomainFilter>('ALL');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // 展开行
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [lineage, setLineage] = useState<MetricSnapshot[]>([]);
  const [lineageLoading, setLineageLoading] = useState(false);

  // 拉取指标列表
  const fetchMetrics = useCallback(async (pageNum = 1) => {
    setLoading(true);
    setError(null);
    try {
      const params: Record<string, unknown> = { page: pageNum, size: METRICS_SIZE };
      if (domainFilter !== 'ALL') params.domain = domainFilter;
      const res = await api.metrics.list(params);
      setMetrics(res.items);
      setTotal(res.total);
      setPage(pageNum);
    } catch {
      setError('加载指标列表失败');
    } finally {
      setLoading(false);
    }
  }, [domainFilter, METRICS_SIZE]);

  useEffect(() => {
    void fetchMetrics(1);
  }, [fetchMetrics]);

  // 展开行：拉取血缘
  async function toggleExpand(metric: MetricDefinition) {
    if (expandedId === metric.id) {
      setExpandedId(null);
      setLineage([]);
      return;
    }
    setExpandedId(metric.id);
    setLineageLoading(true);
    setLineage([]);
    try {
      const snap = await api.metrics.lineage(metric.id);
      setLineage(snap);
    } catch {
      setError('加载指标血缘失败');
    } finally {
      setLineageLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      {/* 标题 */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-slate-800">
            {'指标'}
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            {'指标列表'}
          </p>
        </div>

        {/* 域筛选 + AI 配指标 */}
        <div className="flex items-center gap-2">
          <MetricAdvisorButton
            onApply={(draft: Record<string, unknown>) => {
              // 草稿确认后写入本地状态（轻量回填，刷新列表生效）
              setError(`AI 草稿已生成：${String((draft.metric_name as string | undefined) ?? '未命名')}，请在新建指标表单中使用`);
            }}
          />
          <span className="text-xs text-slate-500">域：</span>
          <select
            value={domainFilter}
            onChange={(e) => setDomainFilter(e.target.value as DomainFilter)}
            className="text-sm border border-slate-300 rounded-md px-2 py-1.5 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {DOMAINS.map((d) => (
              <option key={d} value={d}>
                {d === 'ALL' ? '全部' : d}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* 错误提示 */}
      {error && (
        <div className="px-4 py-3 bg-red-50 border border-red-200 rounded-md text-sm text-red-700">
          {error}
        </div>
      )}

      {/* 指标表格 */}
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
                  <Th>{'编码'}</Th>
                  <Th>{'名称'}</Th>
                  <Th>域</Th>
                  <Th>{'公式'}</Th>
                  <Th>粒度</Th>
                  <Th>单位</Th>
                  <Th>{'负责人'}</Th>
                  <Th>{'版本'}</Th>
                </tr>
              </thead>
              <tbody className="bg-white divide-y divide-slate-100">
                {metrics.length === 0 ? (
                  <tr>
                    <td
                      colSpan={9}
                      className="px-4 py-8 text-center text-sm text-slate-400"
                    >
                      {'暂无数据'}
                    </td>
                  </tr>
                ) : (
                  metrics.map((m) => {
                    const expanded = expandedId === m.id;
                    return (
                      <Fragment key={m.id}>
                        <tr
                          className="hover:bg-slate-50 cursor-pointer"
                          onClick={() => void toggleExpand(m)}
                        >
                          <Td>
                            <span className="text-slate-400">
                              {expanded ? (
                                <ChevronDown className="h-4 w-4" />
                              ) : (
                                <ChevronRight className="h-4 w-4" />
                              )}
                            </span>
                          </Td>
                          <Td>
                            <span className="font-mono text-xs text-slate-700">
                              {m.metric_code}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-sm font-medium text-slate-800">
                              {m.name}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs px-2 py-0.5 bg-slate-100 text-slate-600 rounded">
                              {m.domain}
                            </span>
                          </Td>
                          <Td>
                            <code className="text-xs text-slate-600 font-mono line-clamp-1 max-w-xs">
                              {m.expression}
                            </code>
                          </Td>
                          <Td>
                            <span className="text-xs text-slate-600">
                              {m.grain ?? '—'}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs text-slate-600">
                              {m.unit ?? '—'}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs text-slate-600">
                              {m.owner ?? '—'}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs font-mono text-slate-600">
                              v{m.version}
                            </span>
                          </Td>
                        </tr>
                        {expanded && (
                          <tr className="bg-slate-50/50">
                            <td />
                            <td colSpan={8} className="px-4 py-3">
                              {lineageLoading ? (
                                <Skeleton variant="text" lines={3} />
                              ) : (
                                <div className="space-y-3">
                                  {/* 指标元信息 */}
                                  <div className="bg-white border border-slate-200 rounded-md p-3">
                                    <div className="flex items-center gap-2 mb-2">
                                      <GitFork className="h-4 w-4 text-slate-500" />
                                      <span className="text-sm font-medium text-slate-700">
                                        {'血缘'}
                                      </span>
                                      <span className="text-xs text-slate-400">
                                        metric_id: {m.id}
                                      </span>
                                    </div>
                                    <div className="text-xs text-slate-500">
                                      <span className="text-slate-400">表达式：</span>
                                      <code className="ml-1 font-mono text-slate-700">
                                        {m.expression}
                                      </code>
                                    </div>
                                  </div>

                                  {/* 血缘快照列表 */}
                                  <div>
                                    <div className="text-xs font-medium text-slate-600 mb-2">
                                      {'快照'} ·{' '}
                                      {lineage.length}
                                    </div>
                                    {lineage.length === 0 ? (
                                      <div className="text-xs text-slate-400 py-2">
                                        {'暂无数据'}
                                      </div>
                                    ) : (
                                      <div className="space-y-1.5 max-h-64 overflow-y-auto">
                                        {lineage.map((snap) => (
                                          <div
                                            key={snap.id}
                                            className="flex items-start gap-3 p-2 bg-white border border-slate-200 rounded-md text-xs"
                                          >
                                            <div className="flex-1 min-w-0 grid grid-cols-3 gap-2">
                                              <div>
                                                <div className="text-slate-400">
                                                  subject
                                                </div>
                                                <div className="text-slate-700 font-mono truncate">
                                                  {snap.subject_id ?? '—'}
                                                </div>
                                              </div>
                                              <div>
                                                <div className="text-slate-400">
                                                  period
                                                </div>
                                                <div className="text-slate-700 font-mono">
                                                  {snap.period ?? '—'}
                                                </div>
                                              </div>
                                              <div>
                                                <div className="text-slate-400">
                                                  value
                                                </div>
                                                <div className="text-slate-700 font-mono tabular-nums">
                                                  {snap.value}
                                                </div>
                                              </div>
                                              {snap.lineage && (
                                                <div className="col-span-3">
                                                  <div className="text-slate-400">
                                                    lineage
                                                  </div>
                                                  <code className="text-slate-600 font-mono break-all">
                                                    {snap.lineage}
                                                  </code>
                                                </div>
                                              )}
                                            </div>
                                          </div>
                                        ))}
                                      </div>
                                    )}
                                  </div>
                                </div>
                              )}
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
      {!loading && total > METRICS_SIZE && (
        <div className="flex items-center justify-between text-sm text-slate-500">
          <span>共 {total} 条 · 第 {page}/{Math.max(1, Math.ceil(total / METRICS_SIZE))} 页</span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => void fetchMetrics(page - 1)}
              className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40 hover:bg-slate-50"
            >
              上一页
            </button>
            <button
              type="button"
              disabled={page >= Math.ceil(total / METRICS_SIZE)}
              onClick={() => void fetchMetrics(page + 1)}
              className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40 hover:bg-slate-50"
            >
              下一页
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

// ===== 通用小组件 =====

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
