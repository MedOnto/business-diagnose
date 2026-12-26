// 策略治理中心 - P0-1 多项目支撑（2026-07-25 招待费聚焦）
// 4 子区业务视图：
//   ① 策略列表 - 按 project_version_id 过滤，状态/操作
//   ② 规则-策略联动 - 模拟规则结果，推荐匹配的策略
//   ③ 策略版本管理 - 版本列表 + 发布/下线
//   ④ 策略动作预览 - 查看触发后的动作列表
import { useEffect, useState, useCallback } from 'react';
import {
  Sparkles, Target, ListFilter, Zap, Loader2, AlertCircle,
  CheckCircle2, XCircle, Play, Tag, ChevronRight, Wand2, Power,
} from 'lucide-react';
import { api } from '@/services/api';
import { Skeleton } from '@/components/Skeleton';
import { showToast } from '@/components/Toast';
import { StrategyAdvisorButton } from '@/components/advisor';

type Section = 'list' | 'recommend' | 'versions' | 'actions';

const SECTIONS: Array<{ key: Section; label: string; icon: typeof Target }> = [
  { key: 'list', label: '策略列表', icon: Target },
  { key: 'recommend', label: '规则-策略联动', icon: Wand2 },
  { key: 'versions', label: '版本管理', icon: ListFilter },
  { key: 'actions', label: '动作预览', icon: Zap },
];

const STATUS_BADGE: Record<string, string> = {
  DRAFT: 'bg-slate-100 text-slate-700 border-slate-200',
  ACTIVE: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  RETIRED: 'bg-amber-50 text-amber-700 border-amber-200',
};

interface Strategy {
  id: string;
  code: string;
  name: string;
  status: string;
  project_version_id: string;
  scope?: Record<string, unknown>;
  description?: string;
  created_at?: string;
  updated_at?: string;
}

interface Project {
  id: string;
  code: string;
  name: string;
  versions?: Array<{ id: string; version: string }>;
}
export default function StrategiesPage() {
  const [section, setSection] = useState<Section>('list');
  const [strategies, setStrategies] = useState<Strategy[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedPv, setSelectedPv] = useState<string>('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // 1. 加载策略列表
  const fetchStrategies = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.strategies.list(
        selectedPv ? { project_version_id: selectedPv } : undefined
      );
      // 后端返回 Record<string, unknown>[]，转换为 Strategy[]
      setStrategies(
        (res as Array<Record<string, unknown>>).map((r) => ({
          id: String(r.id ?? ''),
          code: String(r.code ?? ''),
          name: String(r.name ?? ''),
          status: String(r.status ?? 'DRAFT'),
          project_version_id: String(r.project_version_id ?? ''),
          scope: (r.scope as Record<string, unknown> | undefined) ?? undefined,
          description: (r.description as string | undefined) ?? undefined,
          created_at: (r.created_at as string | undefined) ?? undefined,
          updated_at: (r.updated_at as string | undefined) ?? undefined,
        }))
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败');
    } finally {
      setLoading(false);
    }
  }, [selectedPv]);

  // 2. 加载项目列表（用于过滤 project_version_id）
  const fetchProjects = useCallback(async () => {
    try {
      const list = (await api.projects.list()) as unknown as Array<Record<string, unknown>>;
      setProjects(
        list.map((p) => ({
          id: String(p.id ?? ''),
          code: String(p.code ?? ''),
          name: String(p.name ?? ''),
          versions: p.versions as Array<{ id: string; version: string }> | undefined,
        }))
      );
      if (list.length > 0) {
        const first = list[0] as unknown as Record<string, unknown>;
        const versions = first.versions as Array<{ id: string; version: string }> | undefined;
        if (versions && versions.length > 0) {
          setSelectedPv(versions[0].id);
        } else {
          // 没有 versions 字段时，调详情
          try {
            const detail = (await api.projects.get(String(first.id ?? ''))) as unknown as Record<string, unknown>;
            const detailVersions = detail?.versions as Array<{ id: string; version: string }> | undefined;
            if (detailVersions && detailVersions.length > 0) {
              setSelectedPv(detailVersions[0].id);
            }
          } catch (_e) {
            // 忽略
          }
        }
      }
    } catch (e) {
      // 忽略
    }
  }, []);

  useEffect(() => {
    fetchProjects();
  }, [fetchProjects]);

  useEffect(() => {
    fetchStrategies();
  }, [fetchStrategies]);

  // 3. 切换策略状态
  const handleUpdateStatus = async (id: string, status: string) => {
    try {
      await api.strategies.updateStatus(id, { status });
      showToast(`已更新为 ${status}`, 'success');
      await fetchStrategies();
    } catch (e) {
      showToast(e instanceof Error ? e.message : '更新失败', 'error');
    }
  };

  return (
    <div className="flex h-full flex-col">
      {/* Header */}
      <div className="border-b border-slate-200 bg-white px-6 py-4">
        <div className="flex items-center gap-3">
          <div className="rounded-lg bg-gradient-to-br from-violet-500 to-fuchsia-500 p-2">
            <Sparkles className="h-5 w-5 text-white" />
          </div>
          <div>
            <h1 className="text-xl font-semibold text-slate-900">策略治理中心</h1>
            <p className="text-sm text-slate-500">
              多项目支撑 · 规则-策略联动 · 版本化与动作编排
            </p>
          </div>
          <div className="ml-auto">
            <StrategyAdvisorButton
              projectVersionId={selectedPv}
              onApply={(draft: Record<string, unknown>) => {
                showToast(`AI 策略草稿已生成：${String((draft.strategy_name as string | undefined) ?? '未命名')}`, 'success');
                void fetchStrategies();
              }}
            />
          </div>
        </div>
        {/* Section Tabs */}
        <div className="mt-4 flex gap-2">
          {SECTIONS.map((s) => {
            const Icon = s.icon;
            return (
              <button
                key={s.key}
                onClick={() => setSection(s.key)}
                className={`flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                  section === s.key
                    ? 'bg-violet-50 text-violet-700'
                    : 'text-slate-600 hover:bg-slate-50'
                }`}
              >
                <Icon className="h-4 w-4" />
                {s.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Content */}
      <div className="min-w-0 flex-1">
        {section === 'list' && (
          <StrategyListSection
            strategies={strategies}
            projects={projects}
            selectedPv={selectedPv}
            setSelectedPv={setSelectedPv}
            loading={loading}
            error={error}
            onUpdateStatus={handleUpdateStatus}
            onRefresh={fetchStrategies}
          />
        )}
        {section === 'recommend' && (
          <RecommendSection projects={projects} selectedPv={selectedPv} setSelectedPv={setSelectedPv} />
        )}
        {section === 'versions' && <VersionsSection strategies={strategies} />}
        {section === 'actions' && <ActionsSection strategies={strategies} />}
      </div>
    </div>
  );
}

// ============ 子区 1：策略列表 ============
function StrategyListSection({
  strategies, projects, selectedPv, setSelectedPv, loading, error, onUpdateStatus, onRefresh,
}: {
  strategies: Strategy[];
  projects: Project[];
  selectedPv: string;
  setSelectedPv: (v: string) => void;
  loading: boolean;
  error: string | null;
  onUpdateStatus: (id: string, status: string) => void;
  onRefresh: () => void;
}) {
  return (
    <div>
      {/* 过滤栏 */}
      <div className="mb-4 flex items-center gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3">
        <Tag className="h-4 w-4 text-slate-400" />
        <span className="text-sm text-slate-600">项目版本：</span>
        <select
          value={selectedPv}
          onChange={(e) => setSelectedPv(e.target.value)}
          className="rounded-md border border-slate-200 px-2 py-1 text-sm"
        >
          <option value="">全部</option>
          {projects.flatMap((p) =>
            (p.versions || []).map((v) => (
              <option key={v.id} value={v.id}>
                {p.code} - {v.version}
              </option>
            ))
          )}
        </select>
        <button
          onClick={onRefresh}
          className="ml-auto rounded-md bg-slate-100 px-3 py-1 text-sm text-slate-600 hover:bg-slate-200"
        >
          刷新
        </button>
      </div>

      {/* 列表 */}
      {loading ? (
        <Skeleton lines={5} />
      ) : error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-rose-700">
          <AlertCircle className="mr-2 inline h-4 w-4" />
          {error}
        </div>
      ) : strategies.length === 0 ? (
        <div className="rounded-lg border border-slate-200 bg-white p-12 text-center text-slate-400">
          暂无策略。可以通过 API 创建。
        </div>
      ) : (
        <div className="space-y-3">
          {strategies.map((s) => (
            <div key={s.id} className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="flex items-start justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-base font-semibold text-slate-900">{s.name}</span>
                    <span className={`rounded border px-2 py-0.5 text-xs ${STATUS_BADGE[s.status] || 'bg-slate-100'}`}>
                      {s.status}
                    </span>
                  </div>
                  <div className="mt-1 text-sm text-slate-500">
                    code: <code className="rounded bg-slate-100 px-1">{s.code}</code>
                    <span className="ml-3 text-slate-400">id: {s.id}</span>
                  </div>
                  {s.description && (
                    <div className="mt-2 text-sm text-slate-600">{s.description}</div>
                  )}
                  {s.scope && Object.keys(s.scope).length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-2 text-xs">
                      {Object.entries(s.scope).map(([k, v]) => (
                        <span key={k} className="rounded bg-slate-100 px-2 py-0.5 text-slate-600">
                          {k}: {Array.isArray(v) ? v.join(', ') : String(v)}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                <div className="flex gap-2">
                  {s.status !== 'ACTIVE' && (
                    <button
                      onClick={() => onUpdateStatus(s.id, 'ACTIVE')}
                      className="flex items-center gap-1 rounded-md bg-emerald-50 px-3 py-1 text-sm text-emerald-700 hover:bg-emerald-100"
                    >
                      <Power className="h-3 w-3" /> 激活
                    </button>
                  )}
                  {s.status !== 'RETIRED' && (
                    <button
                      onClick={() => onUpdateStatus(s.id, 'RETIRED')}
                      className="flex items-center gap-1 rounded-md bg-amber-50 px-3 py-1 text-sm text-amber-700 hover:bg-amber-100"
                    >
                      <Power className="h-3 w-3" /> 下线
                    </button>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ============ 子区 2：规则-策略联动 ============
function RecommendSection({
  projects, selectedPv, setSelectedPv,
}: {
  projects: Project[];
  selectedPv: string;
  setSelectedPv: (v: string) => void;
}) {
  const [color, setColor] = useState('RED');
  const [classification, setClassification] = useState('RISK');
  const [responseLevel, setResponseLevel] = useState('P0');
  const [domain, setDomain] = useState('D2.ENT');
  const [results, setResults] = useState<Array<{
    strategy: Strategy; version: Record<string, unknown>; actions: Array<Record<string, unknown>>; match_score: number;
  }>>([]);
  const [loading, setLoading] = useState(false);

  const handleRecommend = async () => {
    if (!selectedPv) {
      showToast('请先选择项目版本', 'warning');
      return;
    }
    setLoading(true);
    try {
      const res = await api.strategies.recommend({
        project_version_id: selectedPv,
        rule_result: { color, classification, responseLevel, domain },
      });
      // 后端返回 strategy 为 Record<string, unknown>，转换为 Strategy
      const typed = (res as Array<{
        strategy: Record<string, unknown>;
        version: Record<string, unknown>;
        actions: Array<Record<string, unknown>>;
        match_score: number;
      }>).map((r) => ({
        strategy: r.strategy as unknown as Strategy,
        version: r.version,
        actions: r.actions,
        match_score: r.match_score,
      }));
      setResults(typed);
      showToast(`匹配 ${res.length} 个策略`, 'success');
    } catch (e) {
      showToast(e instanceof Error ? e.message : '推荐失败', 'error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <div className="mb-4 rounded-lg border border-slate-200 bg-white p-4">
        <h3 className="mb-3 text-sm font-semibold text-slate-700">模拟规则结果</h3>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          <div>
            <label className="text-xs text-slate-500">项目版本</label>
            <select
              value={selectedPv}
              onChange={(e) => setSelectedPv(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-200 px-2 py-1 text-sm"
            >
              <option value="">选择...</option>
              {projects.flatMap((p) =>
                (p.versions || []).map((v) => (
                  <option key={v.id} value={v.id}>
                    {p.code} - {v.version}
                  </option>
                ))
              )}
            </select>
          </div>
          <div>
            <label className="text-xs text-slate-500">灯色</label>
            <select value={color} onChange={(e) => setColor(e.target.value)} className="mt-1 w-full rounded-md border border-slate-200 px-2 py-1 text-sm">
              {['GREEN', 'YELLOW', 'RED', 'BLACK'].map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <div>
            <label className="text-xs text-slate-500">分级</label>
            <select value={classification} onChange={(e) => setClassification(e.target.value)} className="mt-1 w-full rounded-md border border-slate-200 px-2 py-1 text-sm">
              {['NONE', 'RISK', 'CONCERN', 'CONCERN_LIGHT', 'SEVERE_FEE_ANOMALY', 'HARD_SIGNAL_TRIGGERED'].map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <div>
            <label className="text-xs text-slate-500">响应级别</label>
            <select value={responseLevel} onChange={(e) => setResponseLevel(e.target.value)} className="mt-1 w-full rounded-md border border-slate-200 px-2 py-1 text-sm">
              {['P0', 'P1', 'P2', ''].map((c) => <option key={c} value={c}>{c || 'NULL'}</option>)}
            </select>
          </div>
          <div>
            <label className="text-xs text-slate-500">域</label>
            <select value={domain} onChange={(e) => setDomain(e.target.value)} className="mt-1 w-full rounded-md border border-slate-200 px-2 py-1 text-sm">
              {['D1', 'D2', 'D2.ENT', 'D4', 'D5'].map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
        </div>
        <button
          onClick={handleRecommend}
          disabled={loading}
          className="mt-4 flex items-center gap-2 rounded-md bg-violet-600 px-4 py-2 text-sm text-white hover:bg-violet-700 disabled:opacity-50"
        >
          {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
          推荐匹配策略
        </button>
      </div>

      {results.length > 0 && (
        <div className="space-y-3">
          {results.map((r, i) => (
            <div key={i} className="rounded-lg border border-emerald-200 bg-emerald-50/30 p-4">
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-base font-semibold text-slate-900">
                    {r.strategy.name} <span className="text-xs text-slate-500">({r.strategy.code})</span>
                  </div>
                  <div className="text-sm text-slate-600">匹配分数: {(r.match_score * 100).toFixed(0)}%</div>
                </div>
                <ChevronRight className="h-5 w-5 text-slate-400" />
              </div>
              {r.actions.length > 0 && (
                <div className="mt-3 border-t border-emerald-200 pt-2">
                  <div className="text-xs font-semibold text-slate-600">触发动作：</div>
                  <div className="mt-1 space-y-1">
                    {r.actions.map((a, j) => (
                      <div key={j} className="rounded bg-white px-2 py-1 text-xs text-slate-700">
                        <span className="font-mono text-violet-600">{String(a.action_type)}</span>
                        {' → '}
                        <span className="text-slate-600">{String(a.target || '-')}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ============ 子区 3：版本管理 ============
function VersionsSection({ strategies }: { strategies: Strategy[] }) {
  if (strategies.length === 0) {
    return <div className="rounded-lg border border-slate-200 bg-white p-12 text-center text-slate-400">暂无策略</div>;
  }
  return (
    <div className="space-y-3">
      {strategies.map((s) => (
        <VersionCard key={s.id} strategy={s} />
      ))}
    </div>
  );
}

function VersionCard({ strategy }: { strategy: Strategy }) {
  const [versions, setVersions] = useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    api.strategies.listVersions(strategy.id)
      .then(setVersions)
      .catch(() => setVersions([]))
      .finally(() => setLoading(false));
  }, [strategy.id]);

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex items-center gap-2">
        <span className="font-semibold text-slate-900">{strategy.name}</span>
        <span className="text-xs text-slate-500">({strategy.code})</span>
      </div>
      {loading ? (
        <Skeleton lines={3} />
      ) : versions.length === 0 ? (
        <div className="mt-2 text-sm text-slate-400">暂无版本</div>
      ) : (
        <div className="mt-3 space-y-1">
          {versions.map((v) => (
            <div key={String(v.id)} className="flex items-center justify-between rounded bg-slate-50 px-3 py-2 text-sm">
              <div>
                <span className="font-mono">{String(v.version)}</span>
                <span className="ml-2 text-xs text-slate-500">{String(v.change_note || '')}</span>
              </div>
              <span className={`rounded border px-2 py-0.5 text-xs ${
                v.approval_status === 'ACTIVE' ? 'border-emerald-200 bg-emerald-50 text-emerald-700' :
                v.approval_status === 'RETIRED' ? 'border-slate-200 bg-slate-100 text-slate-600' :
                'border-amber-200 bg-amber-50 text-amber-700'
              }`}>
                {String(v.approval_status)}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ============ 子区 4：动作预览 ============
interface StrategyAction {
  id: string;
  version_id?: string;
  action_type: string;
  target?: string;
  params?: Record<string, unknown>;
  enabled?: boolean | number;
  sort_order?: number;
}

function ActionsSection({ strategies }: { strategies: Strategy[] }) {
  const [versionId, setVersionId] = useState<string>('');
  const [actions, setActions] = useState<StrategyAction[]>([]);
  const [loading, setLoading] = useState(false);

  // 收集所有版本
  const [allVersions, setAllVersions] = useState<Array<{ id: string; label: string }>>([]);

  useEffect(() => {
    Promise.all(strategies.map((s) => api.strategies.listVersions(s.id).catch(() => [])))
      .then((results) => {
        const flat = results.flat().map((v) => ({
          id: String(v.id),
          label: `${String(v.strategy_id || v.strategyId || '').slice(0, 12)} v${String(v.version)}`,
        }));
        setAllVersions(flat);
        if (flat.length > 0 && !versionId) setVersionId(flat[0].id);
      });
  }, [strategies]);

  useEffect(() => {
    if (!versionId) return;
    setLoading(true);
    api.strategies.listActions(versionId)
      .then((rows) => {
        setActions(
          (rows as Array<Record<string, unknown>>).map((a) => ({
            id: String(a.id ?? ''),
            version_id: (a.version_id as string | undefined) ?? undefined,
            action_type: String(a.action_type ?? ''),
            target: (a.target as string | undefined) ?? undefined,
            params: (a.params as Record<string, unknown> | undefined) ?? undefined,
            enabled: (a.enabled as boolean | number | undefined) ?? false,
            sort_order: (a.sort_order as number | undefined) ?? undefined,
          }))
        );
      })
      .catch(() => setActions([]))
      .finally(() => setLoading(false));
  }, [versionId]);

  return (
    <div>
      <div className="mb-4 rounded-lg border border-slate-200 bg-white p-4">
        <label className="text-sm text-slate-600">选择版本：</label>
        <select
          value={versionId}
          onChange={(e) => setVersionId(e.target.value)}
          className="ml-2 rounded-md border border-slate-200 px-2 py-1 text-sm"
        >
          {allVersions.map((v) => (
            <option key={v.id} value={v.id}>{v.label}</option>
          ))}
        </select>
      </div>

      {loading ? (
        <Skeleton lines={3} />
      ) : actions.length === 0 ? (
        <div className="rounded-lg border border-slate-200 bg-white p-12 text-center text-slate-400">
          暂无动作
        </div>
      ) : (
        <div className="space-y-2">
          {actions.map((a) => (
            <div key={String(a.id)} className="rounded-lg border border-slate-200 bg-white p-3">
              <div className="flex items-center gap-2">
                <Zap className="h-4 w-4 text-amber-500" />
                <span className="font-mono text-violet-600">{String(a.action_type)}</span>
                <span className="text-slate-400">→</span>
                <span className="text-slate-700">{String(a.target || '-')}</span>
                {a.enabled ? (
                  <CheckCircle2 className="ml-auto h-4 w-4 text-emerald-500" />
                ) : (
                  <XCircle className="ml-auto h-4 w-4 text-slate-400" />
                )}
              </div>
              {a.params && Object.keys(a.params as object).length > 0 && (
                <div className="mt-2 rounded bg-slate-50 px-2 py-1 text-xs text-slate-600">
                  <pre className="whitespace-pre-wrap break-all">{JSON.stringify(a.params, null, 2)}</pre>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
