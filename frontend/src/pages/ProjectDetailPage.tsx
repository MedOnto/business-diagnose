// 项目详情页 - 360° 项目级视图
// 3 Tab：总览 / 5 段流水线 / 诊断卡
// 架构师 §1.1：项目 = 平台核心对象；4 Tab 对应 5 段流水线的项目级视图
import { useCallback, useEffect, useState } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  ArrowLeft,
  Database,
  GitBranch,
  Loader2,
  Scale,
  Stethoscope,
} from 'lucide-react';
import { api } from '@/services/api';
import { useAuthStore } from '@/store/authStore';
import { Skeleton } from '@/components/Skeleton';
import type { Project } from '@/types';

type TabKey = 'overview' | 'pipeline' | 'cases';

interface PipelineStage {
  key: 'data' | 'rules' | 'runs' | 'workflow';
  status: 'PASS' | 'WARN' | 'FAIL' | 'PENDING' | 'RUNNING';
  metric: string;
  detail?: string;
  link: string;
}

interface ProjectCase {
  id: string;
  subject: string;
  level: string;
  color: string;
  period: string;
}

const TABS: { key: TabKey; label: string; icon: typeof Activity }[] = [
  { key: 'overview', label: '总览', icon: Stethoscope },
  { key: 'pipeline', label: '5 段流水线', icon: Activity },
  { key: 'cases', label: '诊断卡', icon: Database },
];

const STATUS_CLS: Record<PipelineStage['status'], string> = {
  PASS: 'border-emerald-200 bg-emerald-50',
  WARN: 'border-amber-200 bg-amber-50',
  FAIL: 'border-rose-200 bg-rose-50',
  PENDING: 'border-slate-200 bg-slate-50',
  RUNNING: 'border-blue-200 bg-blue-50',
};

const STATUS_TEXT_CLS: Record<PipelineStage['status'], string> = {
  PASS: 'text-emerald-700',
  WARN: 'text-amber-700',
  FAIL: 'text-rose-700',
  PENDING: 'text-slate-600',
  RUNNING: 'text-blue-700',
};

const STATUS_LABEL: Record<PipelineStage['status'], string> = {
  PASS: '就绪',
  WARN: '关注',
  FAIL: '异常',
  PENDING: '未开始',
  RUNNING: '运行中',
};

const COLOR_BADGE: Record<string, string> = {
  GREEN: 'bg-emerald-100 text-emerald-700',
  YELLOW: 'bg-amber-100 text-amber-700',
  RED: 'bg-rose-100 text-rose-700',
  BLACK: 'bg-slate-700 text-white',
};

const STAGE_META: Record<PipelineStage['key'], { label: string; icon: typeof Database }> = {
  data: { label: '数据采集', icon: Database },
  rules: { label: '决策模板', icon: Scale },
  runs: { label: '诊断运行', icon: Activity },
  workflow: { label: '分发审批', icon: GitBranch },
};

export default function ProjectDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const [tab, setTab] = useState<TabKey>('overview');
  const [project, setProject] = useState<Project | null>(null);
  const [stages, setStages] = useState<PipelineStage[] | null>(null);
  const [cases, setCases] = useState<ProjectCase[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchAll = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const [proj, stageRes, casesRes] = await Promise.all([
        api.projects.get(id).catch(() => null),
        api.projects.pipelineStatus(id).catch(() => null),
        api.cases.list({ project_id: id, size: 200 }).catch(() => null),
      ]);
      setProject((proj as Project | null) ?? null);
      setStages((stageRes?.stages as PipelineStage[] | undefined) ?? null);
      setCases((casesRes?.items as unknown as ProjectCase[]) ?? []);
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载项目详情失败');
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void fetchAll();
  }, [fetchAll]);

  if (!id) {
    return (
      <div className="text-sm text-slate-500">无效的项目 ID</div>
    );
  }

  return (
    <div className="space-y-5">
      {/* 顶部返回 + 标题 */}
      <div className="flex items-start justify-between flex-wrap gap-3">
        <div className="flex items-start gap-3">
          <button
            onClick={() => navigate('/projects')}
            className="shrink-0 inline-flex items-center justify-center h-9 w-9 rounded-md border border-slate-200 bg-white hover:bg-slate-50"
            aria-label="返回项目列表"
          >
            <ArrowLeft className="h-4 w-4 text-slate-600" />
          </button>
          <div>
            <h1 className="text-2xl font-semibold text-slate-900 flex items-center gap-2">
              {project?.name ?? '项目详情'}
              {project && (
                <span
                  className={`text-2xs px-1.5 py-0.5 rounded ${
                    project.status === 'ACTIVE'
                      ? 'bg-emerald-50 text-emerald-700'
                      : 'bg-slate-100 text-slate-600'
                  }`}
                >
                  {project.status}
                </span>
              )}
            </h1>
            <p className="text-sm text-slate-500 mt-1">
              {project?.code ?? id} · 360° 项目级视图
            </p>
          </div>
        </div>
        <div className="text-right text-sm text-slate-500">
          <div>欢迎，{user?.name ?? '用户'}</div>
          <div className="text-xs">项目 ID：{id}</div>
        </div>
      </div>

      {/* 错误提示 */}
      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700 flex items-center gap-2">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      {/* Tab 切换 */}
      <div className="border-b border-slate-200">
        <nav className="flex gap-1 -mb-px">
          {TABS.map((tdef) => {
            const Icon = tdef.icon;
            const active = tab === tdef.key;
            return (
              <button
                key={tdef.key}
                onClick={() => setTab(tdef.key)}
                className={`inline-flex items-center gap-1.5 px-3 py-2 text-sm border-b-2 ${
                  active
                    ? 'border-blue-600 text-blue-600 font-medium'
                    : 'border-transparent text-slate-500 hover:text-slate-700'
                }`}
              >
                <Icon className="h-4 w-4" />
                {tdef.label}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Tab 内容 */}
      {tab === 'overview' && (
        <OverviewTab project={project} stages={stages} loading={loading} />
      )}
      {tab === 'pipeline' && <PipelineTab stages={stages} loading={loading} />}
      {tab === 'cases' && <CasesTab cases={cases} loading={loading} projectId={id} />}
    </div>
  );
}

// ===== Tab 子组件 =====

function OverviewTab({
  project,
  stages,
  loading,
}: {
  project: Project | null;
  stages: PipelineStage[] | null;
  loading: boolean;
}) {
  return (
    <div className="space-y-5">
      {/* 10 字段项目元信息 */}
      <div className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-sm font-medium text-slate-700 mb-3">项目元信息（10 字段）</h2>
        {project ? (
          <dl className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">
            <Field label="项目代码" value={project.code} />
            <Field label="项目名称" value={project.name} />
            <Field label="Owner" value={project.owner ?? '-'} />
            <Field label="域范围" value={project.domain_scope ?? '-'} />
            <Field label="生命周期" value={project.lifecycle ?? '-'} />
            <Field label="状态" value={project.status} />
            <Field label="描述" value={project.description ?? '-'} fullWidth />
          </dl>
        ) : (
          <Skeleton className="h-24" />
        )}
      </div>

      {/* 5 段流水线精简 */}
      <div>
        <h2 className="text-sm font-medium text-slate-700 mb-2 flex items-center gap-2">
          <span>5 段流水线状态（项目级）</span>
          {loading && <Loader2 className="h-3.5 w-3.5 animate-spin text-slate-400" />}
        </h2>
        {stages === null ? (
          <Skeleton className="h-24" />
        ) : stages.length === 0 ? (
          <div className="rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
            暂无 5 段流水线数据
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {stages.map((s) => {
              const meta = STAGE_META[s.key];
              const Icon = meta.icon;
              return (
                <Link
                  key={s.key}
                  to={s.link}
                  className={`block rounded-lg border p-3 hover:shadow-md transition ${STATUS_CLS[s.status]}`}
                >
                  <div className="flex items-center gap-1.5 mb-2">
                    <Icon className={`h-4 w-4 ${STATUS_TEXT_CLS[s.status]}`} />
                    <span className={`text-sm font-medium ${STATUS_TEXT_CLS[s.status]}`}>
                      {meta.label}
                    </span>
                  </div>
                  <div className="text-xl font-semibold text-slate-900">{s.metric}</div>
                  <div className="text-xs text-slate-500 mt-1">
                    <span className={`font-medium ${STATUS_TEXT_CLS[s.status]}`}>
                      {STATUS_LABEL[s.status]}
                    </span>
                    {s.detail && <span> · {s.detail}</span>}
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </div>

      {/* 通俗说明 */}
      <div className="rounded-lg border border-blue-200 bg-blue-50/50 p-4">
        <div className="text-sm text-slate-800 font-medium mb-1">项目级 3 Tab 说明</div>
        <ul className="text-xs text-slate-600 space-y-1 list-disc list-inside">
          <li>总览：项目元信息 + 5 段流水线精简</li>
          <li>5 段流水线：项目级流水线状态 + 指标趋势</li>
          <li>诊断卡：该项目的所有诊断卡</li>
        </ul>
        <div className="text-xs text-slate-500 mt-2">
          项目作为平台核心对象，3 Tab 对应 5 段流水线的项目级视图。
        </div>
      </div>
    </div>
  );
}

function Field({ label, value, fullWidth }: { label: string; value: string; fullWidth?: boolean }) {
  return (
    <div className={fullWidth ? 'md:col-span-2' : ''}>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="text-sm text-slate-900 mt-0.5">{value || '-'}</dd>
    </div>
  );
}

function PipelineTab({
  stages,
  loading,
}: {
  stages: PipelineStage[] | null;
  loading: boolean;
}) {
  if (stages === null) {
    return <Skeleton className="h-40" />;
  }
  if (stages.length === 0) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
        暂无 5 段流水线数据
      </div>
    );
  }
  return (
    <div className="space-y-3">
      {loading && <Loader2 className="h-4 w-4 animate-spin text-slate-400 inline" />}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {stages.map((s) => {
          const meta = STAGE_META[s.key];
          const Icon = meta.icon;
          return (
            <Link
              key={s.key}
              to={s.link}
              className={`block rounded-lg border p-4 hover:shadow-md transition ${STATUS_CLS[s.status]}`}
            >
              <div className="flex items-center gap-2 mb-2">
                <Icon className={`h-5 w-5 ${STATUS_TEXT_CLS[s.status]}`} />
                <span className={`text-sm font-medium ${STATUS_TEXT_CLS[s.status]}`}>
                  {meta.label}
                </span>
                <span className={`ml-auto text-2xs px-1.5 py-0.5 rounded ${STATUS_TEXT_CLS[s.status]} ${STATUS_CLS[s.status]}`}>
                  {STATUS_LABEL[s.status]}
                </span>
              </div>
              <div className="text-2xl font-semibold text-slate-900">{s.metric}</div>
              {s.detail && <div className="text-xs text-slate-500 mt-1">{s.detail}</div>}
              <div className="text-xs text-blue-600 mt-2">进入 {meta.label} →</div>
            </Link>
          );
        })}
      </div>
    </div>
  );
}

function CasesTab({
  cases,
  loading,
  projectId: _projectId,
}: {
  cases: ProjectCase[] | null;
  loading: boolean;
  projectId: string;
}) {
  if (cases === null) {
    return <Skeleton className="h-40" />;
  }
  if (cases.length === 0) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
        该项目暂无诊断卡。<br />
        <Link to="/runs" className="text-blue-600 hover:underline">去诊断运行触发一次 →</Link>
      </div>
    );
  }
  return (
    <div className="rounded-lg border border-slate-200 bg-white">
      {loading && <Loader2 className="h-4 w-4 animate-spin text-slate-400 m-4 inline" />}
      <table className="w-full text-sm">
        <thead className="bg-slate-50 text-xs text-slate-500">
          <tr>
            <th className="text-left px-4 py-2">对象</th>
            <th className="text-left px-4 py-2">层级</th>
            <th className="text-left px-4 py-2">周期</th>
            <th className="text-left px-4 py-2">灯色</th>
            <th className="text-left px-4 py-2">操作</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {cases.map((c) => (
            <tr key={c.id} className="hover:bg-slate-50">
              <td className="px-4 py-2 text-slate-800">{c.subject}</td>
              <td className="px-4 py-2 text-slate-600">{c.level}</td>
              <td className="px-4 py-2 text-slate-500">{c.period}</td>
              <td className="px-4 py-2">
                <span
                  className={`text-2xs px-1.5 py-0.5 rounded font-medium ${
                    COLOR_BADGE[c.color] ?? 'bg-slate-100 text-slate-600'
                  }`}
                >
                  {c.color}
                </span>
              </td>
              <td className="px-4 py-2">
                <Link
                  to={`/cases/${c.id}`}
                  className="text-blue-600 hover:underline text-xs"
                >
                  查看 →
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
