// 集团业务诊断 - 审计与治理中心
// 2 Tab：事件检索 / trace 链路
import {
  Fragment,
  useMemo,
  useState,
  type FormEvent,
  type ReactNode,
} from 'react';
import { motion } from 'framer-motion';
import {
  ChevronDown,
  ChevronRight,
  Link2,
  ListChecks,
  Search,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import {
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
} from 'recharts';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { PageHeader } from '@/components/layout/PageHeader';
import { api } from '@/services/api';
import { PermissionGate } from '@/components/PermissionGate';
import { Skeleton } from '@/components/Skeleton';
import type {
  AuditEvent,
  TraceByEntityResponse,
} from '@/types';

// ===== 通用样式 =====
const INPUT_CLS =
  'w-full px-3 py-2 text-sm border border-subtle rounded-lg focus:outline-none focus:ring-2 focus:ring-accent focus:border-transparent';
const CARD_CLS = 'surface-card';
const PILL_BASE =
  'inline-flex items-center gap-1 text-xs px-2 py-0.5 border rounded-full';
const STATS_COLORS = [
  '#3b82f6',
  '#8b5cf6',
  '#10b981',
  '#f59e0b',
  '#f97316',
  '#ef4444',
  '#64748b',
];

// ===== 辅助组件 =====

function eventTypeBadgeClass(type: string | undefined): string {
  switch (type) {
    case 'LOGIN':
      return 'bg-blue-50 text-blue-700 border-blue-200';
    case 'RULE_PUBLISHED':
      return 'bg-purple-50 text-purple-700 border-purple-200';
    case 'CASE_PUBLISHED':
      return 'bg-green-50 text-green-700 border-green-200';
    case 'WORKFLOW_TRANSITION':
      return 'bg-yellow-50 text-yellow-700 border-yellow-200';
    case 'APPEAL_DECIDED':
      return 'bg-orange-50 text-orange-700 border-orange-200';
    case 'AGENT_OUTPUT_BLOCKED':
      return 'bg-red-50 text-red-700 border-red-200';
    case 'EXPORT':
      return 'bg-indigo-50 text-indigo-700 border-indigo-200';
    default:
      return 'bg-slate-100 text-slate-600 border-slate-200';
  }
}

interface PieItem {
  name: string;
  value: number;
  color: string;
}

function PieTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload: PieItem }>;
}) {
  if (!active || !payload || payload.length === 0) return null;
  const item = payload[0]?.payload;
  if (!item) return null;
  return (
    <div className="bg-white border border-slate-200 rounded-md shadow-md px-3 py-2 text-xs">
      <div className="flex items-center gap-2">
        <span
          className="inline-block h-2 w-2 rounded-full"
          style={{ backgroundColor: item.color }}
        />
        <span className="text-slate-600">{item.name}</span>
        <span className="ml-auto font-medium text-slate-800">{item.value}</span>
      </div>
    </div>
  );
}

function stringifyMetadata(md: Record<string, unknown> | string | undefined): string {
  if (!md) return '—';
  if (typeof md === 'string') return md;
  try {
    return JSON.stringify(md, null, 2);
  } catch {
    return String(md);
  }
}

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
    <td className={`px-4 py-3 text-sm text-slate-700 ${className}`}>
      {children}
    </td>
  );
}

// ===== Tab 配置 =====
type TabKey = 'events' | 'trace';

const TABS: Array<{ key: TabKey; label: string; icon: ReactNode }> = [
  { key: 'events', label: '事件检索', icon: <ListChecks className="h-4 w-4" /> },
  { key: 'trace', label: 'trace 链路', icon: <Link2 className="h-4 w-4" /> },
];

const EVENT_TYPE_OPTIONS = [
  '',
  'LOGIN',
  'RULE_PUBLISHED',
  'CASE_PUBLISHED',
  'WORKFLOW_TRANSITION',
  'APPEAL_DECIDED',
  'AGENT_OUTPUT_BLOCKED',
  'EXPORT',
];

const PAGE_LIMIT = 20;

// ============================================================
// 主页面
// ============================================================
export default function AuditPage() {
  const [tab, setTab] = useState<TabKey>('events');

  return (
    <PermissionGate
      perm="audit:read"
      fallback={
        <div>
          <div className="px-4 py-3 bg-yellow-50 border border-yellow-200 rounded-md text-sm text-yellow-700">
            无审计日志查看权限
          </div>
        </div>
      }
    >
      <div className="space-y-4">
        <PageHeader title="审计" description="审计事件 · 链路追溯" />

        {/* Tab 栏 */}
        <div className="border-b border-subtle">
          <div className="flex items-center gap-1">
            {TABS.map((tt) => {
              const active = tab === tt.key;
              return (
                <button
                  key={tt.key}
                  type="button"
                  onClick={() => setTab(tt.key)}
                  className={`inline-flex items-center gap-1.5 px-4 py-2 text-sm font-medium border-b-2 -mb-px transition ${
                    active
                      ? 'text-accent border-accent'
                      : 'text-slate-500 border-transparent hover:text-slate-700 hover:border-slate-300'
                  }`}
                >
                  {tt.icon}
                  {tt.label}
                </button>
              );
            })}
          </div>
        </div>

        {tab === 'events' && <EventsTab />}
        {tab === 'trace' && <TraceTab />}
      </div>
    </PermissionGate>
  );
}

// ============================================================
// Tab 1：事件检索
// ============================================================
function EventsTab() {
  const [eventType, setEventType] = useState('');
  const [actor, setActor] = useState('');
  const [targetType, setTargetType] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [offset, setOffset] = useState(0);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const eventsQuery = useQuery({
    queryKey: ['audit', 'events', eventType, actor, targetType, dateFrom, dateTo, offset],
    queryFn: () => {
      const params: Record<string, unknown> = { limit: PAGE_LIMIT, offset };
      if (eventType) params.event_type = eventType;
      if (actor) params.actor = actor;
      if (targetType) params.target_type = targetType;
      if (dateFrom) params.start_at = dateFrom;
      if (dateTo) params.end_at = dateTo;
      return api.audit.events(params);
    },
    placeholderData: keepPreviousData,
  });

  const statsQuery = useQuery({
    queryKey: ['audit', 'stats'],
    queryFn: () => api.audit.stats(),
  });

  const events = eventsQuery.data ?? [];
  const loading = eventsQuery.isPending;
  const error = eventsQuery.isError ? '加载审计事件失败' : null;
  const stats = statsQuery.data ?? {};

  const pieData = useMemo<PieItem[]>(
    () =>
      Object.entries(stats).map(([name, value], idx) => ({
        name,
        value,
        color: STATS_COLORS[idx % STATS_COLORS.length],
      })),
    [stats]
  );

  const canPrev = offset > 0;
  const canNext = events.length === PAGE_LIMIT;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
      <div className="lg:col-span-2 space-y-3">
        {/* 筛选 */}
        <div className={`${CARD_CLS} p-4 space-y-3`}>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">
                事件类型
              </label>
              <select
                value={eventType}
                onChange={(e) => setEventType(e.target.value)}
                className={INPUT_CLS}
              >
                {EVENT_TYPE_OPTIONS.map((opt) => (
                  <option key={opt} value={opt}>
                    {opt === '' ? '全部' : opt}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">
                操作人
              </label>
              <input
                type="text"
                value={actor}
                onChange={(e) => setActor(e.target.value)}
                className={INPUT_CLS}
                placeholder="操作人"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">
                target_type
              </label>
              <input
                type="text"
                value={targetType}
                onChange={(e) => setTargetType(e.target.value)}
                className={INPUT_CLS}
                placeholder="目标类型"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">
                起始日期
              </label>
              <input
                type="date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                className={INPUT_CLS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">
                结束日期
              </label>
              <input
                type="date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                className={INPUT_CLS}
              />
            </div>
          </div>
          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                setEventType('');
                setActor('');
                setTargetType('');
                setDateFrom('');
                setDateTo('');
                setOffset(0);
              }}
              className="px-3 py-1.5 text-sm text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 transition"
            >
              重置
            </button>
            <button
              type="button"
              onClick={() => {
                setOffset(0);
                void eventsQuery.refetch();
              }}
              className="inline-flex items-center gap-1 px-3 py-1.5 text-sm text-white bg-accent hover:opacity-95 rounded-lg transition"
            >
              <Search className="h-4 w-4" />
              搜索
            </button>
          </div>
        </div>

        {error && (
          <div className="px-4 py-3 bg-red-50 border border-red-200 rounded-md text-sm text-red-700">
            {error}
          </div>
        )}

        {loading ? (
          <Skeleton variant="card" height={360} />
        ) : (
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            className={`${CARD_CLS} overflow-hidden`}
          >
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200">
                <thead className="bg-slate-50">
                  <tr>
                    <Th className="w-10" />
                    <Th>occurred_at</Th>
                    <Th>事件类型</Th>
                    <Th>操作人</Th>
                    <Th>操作</Th>
                    <Th>target</Th>
                  </tr>
                </thead>
                <tbody className="bg-white divide-y divide-slate-100">
                  {events.length === 0 ? (
                    <tr>
                      <td
                        colSpan={6}
                        className="px-4 py-8 text-center text-sm text-slate-400"
                      >
                        暂无数据
                      </td>
                    </tr>
                  ) : (
                    events.map((ev) => {
                      const expanded = expandedId === ev.id;
                      const signed = Boolean(ev.signature);
                      return (
                        <Fragment key={ev.id}>
                          <tr className="hover:bg-slate-50">
                            <Td>
                              <button
                                type="button"
                                onClick={() =>
                                  setExpandedId((prev) =>
                                    prev === ev.id ? null : ev.id
                                  )
                                }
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
                              <span className="text-xs text-slate-500 tabular-nums">
                                {ev.occurred_at
                                  ? new Date(ev.occurred_at).toLocaleString()
                                  : '—'}
                              </span>
                            </Td>
                            <Td>
                              <span
                                className={`text-2xs px-1.5 py-0.5 border rounded-full ${eventTypeBadgeClass(
                                  ev.event_type
                                )}`}
                              >
                                {ev.event_type ?? '—'}
                              </span>
                            </Td>
                            <Td>
                              <span className="text-xs text-slate-600 font-mono">
                                {ev.actor ?? '—'}
                              </span>
                            </Td>
                            <Td>
                              <span className="text-xs text-slate-600">
                                {ev.action ?? '—'}
                              </span>
                            </Td>
                            <Td>
                              <span className="text-xs text-slate-500">
                                {ev.target_type ?? '—'}/
                                <span className="font-mono">
                                  {ev.target_id ?? '—'}
                                </span>
                              </span>
                            </Td>
                          </tr>
                          {expanded && (
                            <tr className="bg-slate-50/50">
                              <td />
                              <td colSpan={5} className="px-4 py-3">
                                <div className="space-y-3">
                                  <div>
                                    <div className="text-xs font-medium text-slate-600 mb-1">
                                      签名验证
                                    </div>
                                    {signed ? (
                                      <span
                                        className={`${PILL_BASE} text-green-700 bg-green-50 border-green-200`}
                                      >
                                        <ShieldCheck className="h-3 w-3" />
                                        已签名
                                      </span>
                                    ) : (
                                      <span
                                        className={`${PILL_BASE} text-red-700 bg-red-50 border-red-200`}
                                      >
                                        <ShieldAlert className="h-3 w-3" />
                                        未签名
                                      </span>
                                    )}
                                    {ev.trace_id && (
                                      <span className="ml-2 text-xs text-slate-500">
                                        trace:{' '}
                                        <span className="font-mono">
                                          {ev.trace_id}
                                        </span>
                                      </span>
                                    )}
                                  </div>
                                  <div>
                                    <div className="text-xs font-medium text-slate-600 mb-1">
                                      metadata
                                    </div>
                                    <pre className="text-xs text-slate-700 bg-white border border-slate-200 rounded-md p-2 max-h-40 overflow-auto whitespace-pre-wrap">
                                      {stringifyMetadata(ev.metadata)}
                                    </pre>
                                  </div>
                                  {ev.reason && (
                                    <div>
                                      <div className="text-xs font-medium text-slate-600 mb-1">
                                        reason
                                      </div>
                                      <div className="text-xs text-slate-600">
                                        {ev.reason}
                                      </div>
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
            <div className="flex items-center justify-between px-4 py-2 border-t border-slate-100">
              <span className="text-xs text-slate-500">
                offset {offset} · 本页 {events.length} 条
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={!canPrev}
                  onClick={() => setOffset((o) => Math.max(0, o - PAGE_LIMIT))}
                  className="px-2.5 py-1 text-xs text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 disabled:opacity-40 transition"
                >
                  上一页
                </button>
                <button
                  type="button"
                  disabled={!canNext}
                  onClick={() => setOffset((o) => o + PAGE_LIMIT)}
                  className="px-2.5 py-1 text-xs text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 disabled:opacity-40 transition"
                >
                  下一页
                </button>
              </div>
            </div>
          </motion.div>
        )}
      </div>

      {/* 右侧：饼图 */}
      <div className="space-y-4">
        <div className={`${CARD_CLS} p-4`}>
          <h3 className="text-sm font-medium text-slate-700 mb-3">
            事件类型分布
          </h3>
          {pieData.length === 0 ? (
            <div className="h-48 flex items-center justify-center text-sm text-slate-400">
              暂无数据
            </div>
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie
                  data={pieData}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  outerRadius={70}
                  innerRadius={36}
                  paddingAngle={2}
                >
                  {pieData.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip content={<PieTooltip />} />
                <Legend
                  wrapperStyle={{ fontSize: 11, paddingTop: 4 }}
                  iconType="circle"
                />
              </PieChart>
            </ResponsiveContainer>
          )}
        </div>
        <div className={`${CARD_CLS} p-4 text-xs text-slate-500 leading-6`}>
          <h3 className="text-sm font-medium text-slate-700 mb-2">
            关于审计
          </h3>
          <p>
            每一条治理类操作（登录、规则发布、案例发布、工作流迁移、申诉决议、
            智能体输出被拦截、数据导出）都会写入审计事件并 HMAC 签名，
            任何篡改都会让签名校验失败。
          </p>
          <p className="mt-2">
            所有事件携带 <code className="font-mono">trace_id</code>，
            可在「trace 链路」Tab 按 ID 或按实体聚合查看。
          </p>
        </div>
      </div>
    </div>
  );
}

// ============================================================
// Tab 2：trace 链路
// ============================================================
function TraceTab() {
  const [traceId, setTraceId] = useState('');
  const [traceEvents, setTraceEvents] = useState<AuditEvent[] | null>(null);
  const [traceLoading, setTraceLoading] = useState(false);
  const [traceError, setTraceError] = useState<string | null>(null);

  // 按实体聚合
  const [entityType, setEntityType] = useState('case');
  const [entityId, setEntityId] = useState('');
  const [entityResult, setEntityResult] = useState<TraceByEntityResponse | null>(
    null
  );
  const [entityLoading, setEntityLoading] = useState(false);
  const [entityError, setEntityError] = useState<string | null>(null);

  async function handleTraceQuery(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const id = traceId.trim();
    if (!id) return;
    setTraceLoading(true);
    setTraceError(null);
    setTraceEvents(null);
    try {
      const list = await api.audit.trace(id);
      setTraceEvents(list);
    } catch {
      setTraceError(`查询 trace ${id} 失败`);
    } finally {
      setTraceLoading(false);
    }
  }

  async function handleEntityQuery(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!entityId.trim()) return;
    setEntityLoading(true);
    setEntityError(null);
    setEntityResult(null);
    try {
      const res = await api.audit.traceByEntity({
        target_type: entityType,
        target_id: entityId.trim(),
      });
      setEntityResult(res);
    } catch {
      setEntityError(`按实体聚合失败：${entityType}/${entityId}`);
    } finally {
      setEntityLoading(false);
    }
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      {/* 左：按 trace_id 查询 */}
      <div className={`${CARD_CLS} p-4`}>
        <h3 className="text-sm font-medium text-slate-700 mb-3">
          trace 链路
        </h3>
        <form
          onSubmit={handleTraceQuery}
          className="flex items-center gap-2 mb-3"
        >
          <input
            type="text"
            value={traceId}
            onChange={(e) => setTraceId(e.target.value)}
            placeholder="输入 trace_id"
            className={`${INPUT_CLS} flex-1 font-mono`}
          />
          <button
            type="submit"
            disabled={traceLoading}
            className="inline-flex items-center gap-1 px-3 py-2 text-sm text-white bg-blue-600 hover:bg-blue-700 disabled:bg-slate-300 rounded-md transition"
          >
            <Search className="h-4 w-4" />
            查询
          </button>
        </form>
        {traceError && (
          <div className="text-xs text-red-700 mb-2">{traceError}</div>
        )}
        {traceEvents !== null && (
          <div className="space-y-1.5 max-h-[480px] overflow-y-auto">
            {traceEvents.length === 0 ? (
              <div className="text-xs text-slate-400 py-2">
                暂无数据
              </div>
            ) : (
              traceEvents.map((ev, idx) => (
                <div
                  key={ev.id ?? idx}
                  className="border-l-2 border-blue-300 pl-3 py-1"
                >
                  <div className="flex items-center gap-2">
                    <span className="text-2xs text-slate-400 tabular-nums">
                      {ev.occurred_at
                        ? new Date(ev.occurred_at).toLocaleTimeString()
                        : '—'}
                    </span>
                    <span
                      className={`text-2xs px-1.5 py-0.5 border rounded-full ${eventTypeBadgeClass(
                        ev.event_type
                      )}`}
                    >
                      {ev.event_type ?? '—'}
                    </span>
                  </div>
                  <div className="text-xs text-slate-600 mt-0.5">
                    {ev.actor ?? '—'} · {ev.action ?? '—'}
                  </div>
                  {ev.reason && (
                    <div className="text-2xs text-slate-500 mt-0.5">
                      {ev.reason}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        )}
      </div>

      {/* 右：按实体聚合 */}
      <div className={`${CARD_CLS} p-4`}>
        <h3 className="text-sm font-medium text-slate-700 mb-3">
          按实体聚合 trace 链路
        </h3>
        <form
          onSubmit={handleEntityQuery}
          className="flex items-center gap-2 mb-3"
        >
          <select
            value={entityType}
            onChange={(e) => setEntityType(e.target.value)}
            className={`${INPUT_CLS} w-32`}
          >
            <option value="case">case</option>
            <option value="knowledge">knowledge</option>
            <option value="pdca">pdca</option>
            <option value="project">project</option>
            <option value="rule">rule</option>
            <option value="export_request">export_request</option>
          </select>
          <input
            type="text"
            value={entityId}
            onChange={(e) => setEntityId(e.target.value)}
            placeholder="实体 ID"
            className={`${INPUT_CLS} flex-1 font-mono`}
          />
          <button
            type="submit"
            disabled={entityLoading}
            className="inline-flex items-center gap-1 px-3 py-2 text-sm text-white bg-indigo-600 hover:bg-indigo-700 disabled:bg-slate-300 rounded-md transition"
          >
            <Search className="h-4 w-4" />
            聚合
          </button>
        </form>
        {entityError && (
          <div className="text-xs text-red-700 mb-2">{entityError}</div>
        )}
        {entityResult && (
          <div className="space-y-3">
            {/* 摘要 */}
            <div className="grid grid-cols-3 gap-2 text-xs">
              <div className="bg-slate-50 border border-slate-200 rounded-md p-2">
                <div className="text-slate-500">总事件数</div>
                <div className="text-base font-semibold text-slate-800">
                  {entityResult.summary.total_events}
                </div>
              </div>
              <div className="bg-slate-50 border border-slate-200 rounded-md p-2">
                <div className="text-slate-500">trace 链</div>
                <div className="text-base font-semibold text-slate-800">
                  {entityResult.summary.trace_count}
                </div>
              </div>
              <div className="bg-slate-50 border border-slate-200 rounded-md p-2">
                <div className="text-slate-500">孤立事件</div>
                <div className="text-base font-semibold text-slate-800">
                  {entityResult.summary.standalone_count}
                </div>
              </div>
            </div>
            {/* 类型分布 */}
            {Object.keys(entityResult.summary.by_type).length > 0 && (
              <div>
                <div className="text-xs font-medium text-slate-600 mb-1">
                  按类型
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {Object.entries(entityResult.summary.by_type).map(
                    ([type, count]) => (
                      <span
                        key={type}
                        className={`${PILL_BASE} ${eventTypeBadgeClass(type)}`}
                      >
                        {type}: {count}
                      </span>
                    )
                  )}
                </div>
              </div>
            )}
            {/* 链路列表 */}
            {entityResult.chains.length === 0 &&
            entityResult.standalone.length === 0 ? (
              <div className="text-xs text-slate-400 py-2">
                暂无数据
              </div>
            ) : (
              <div className="space-y-2 max-h-[360px] overflow-y-auto">
                {entityResult.chains.map((c) => (
                  <div
                    key={c.trace_id}
                    className="border border-slate-200 rounded-md p-2"
                  >
                    <div className="flex items-center gap-2 mb-1">
                      <Link2 className="h-3 w-3 text-indigo-500" />
                      <span className="font-mono text-xs text-slate-700">
                        {c.trace_id}
                      </span>
                      <span className="text-2xs text-slate-500">
                        {c.event_count} 步
                      </span>
                    </div>
                    {c.events.map((ev, idx) => (
                      <div
                        key={ev.id ?? idx}
                        className="text-2xs text-slate-600 border-l border-slate-200 pl-2 py-0.5 ml-1"
                      >
                        <span className="text-slate-400">
                          {ev.occurred_at
                            ? new Date(ev.occurred_at).toLocaleTimeString()
                            : '—'}
                        </span>{' '}
                        · {ev.event_type} · {ev.action} · {ev.actor ?? '—'}
                      </div>
                    ))}
                  </div>
                ))}
                {entityResult.standalone.length > 0 && (
                  <div className="border border-dashed border-slate-200 rounded-md p-2">
                    <div className="text-xs font-medium text-slate-600 mb-1">
                      孤立事件（无 trace_id）
                    </div>
                    {entityResult.standalone.map((ev, idx) => (
                      <div
                        key={ev.id ?? idx}
                        className="text-2xs text-slate-500 py-0.5"
                      >
                        {ev.occurred_at
                          ? new Date(ev.occurred_at).toLocaleString()
                          : '—'}{' '}
                        · {ev.event_type} · {ev.actor ?? '—'}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
