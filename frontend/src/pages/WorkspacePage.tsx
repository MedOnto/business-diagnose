// 业务诊断平台门户 - 统一入口
// 架构师 ADR-01：统一入口在工作协同
// 5 段流水线状态可视化（数据采集 / 决策模板 / 诊断运行 / 分发审批）
import { useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { PageHeader } from '@/components/layout/PageHeader';
import { Link, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Database,
  GitBranch,
  Loader2,
  Scale,
  TrendingUp,
} from 'lucide-react';
import { useAuthStore } from '@/store/authStore';
import { PermissionGate } from '@/components/PermissionGate';
import { Skeleton } from '@/components/Skeleton';
import { MergedTodosCard } from '@/components/MergedTodosCard';
import { api } from '@/services/api';
import type { PipelineStageStatus } from '@/types';

// PipelineStage 别名（与 types/index.ts 保持一致）
type PipelineStage = PipelineStageStatus;



const STAGE_META: Record<PipelineStage['key'], { label: string; icon: any; color: string }> = {
  data: { label: '数据采集', icon: Database, color: 'blue' },
  rules: { label: '决策模板', icon: Scale, color: 'indigo' },
  runs: { label: '诊断运行', icon: Activity, color: 'amber' },
  workflow: { label: '分发审批', icon: GitBranch, color: 'rose' },
};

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

export default function WorkspacePage() {
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);

  const [todoPage, setTodoPage] = useState(1);
  const TODO_SIZE = 20;
  const pipeline = useQuery({ queryKey: ['workspace', 'pipeline'], queryFn: () => api.workspace.pipelineStatus() });
  const activity = useQuery({ queryKey: ['workspace', 'activity'], queryFn: () => api.workspace.recentActivity() });
  const recent = useQuery({ queryKey: ['workspace', 'projects'], queryFn: () => api.workspace.recentProjects() });
  const todoQuery = useQuery({
    queryKey: ['workspace', 'todos', todoPage],
    queryFn: () => api.workspace.myTodos({ page: todoPage, size: TODO_SIZE }),
    placeholderData: keepPreviousData,
  });
  const stages = pipeline.isPending ? null : pipeline.data?.stages ?? [];
  const activities = activity.isPending ? null : activity.data?.items ?? [];
  const projects = recent.isPending ? null : recent.data?.items ?? [];
  const todos = todoQuery.isPending ? null : todoQuery.data?.items ?? [];
  const todoTotal = todoQuery.data?.total ?? 0;
  const loading = pipeline.isFetching;
  const error = [pipeline, activity, recent, todoQuery].some((query) => query.isError) ? '部分工作台数据加载失败' : null;
  const todoTotalPages = Math.max(1, Math.ceil(todoTotal / TODO_SIZE));
  const goTodoPage = (p: number) => { if (p >= 1 && p <= todoTotalPages) setTodoPage(p); };

  return (
    <div className="space-y-5">
      <PageHeader title="工作台" description={`欢迎，${user?.name ?? '用户'}`} actions={
        <PermissionGate perm="governance:read">
          <Link to="/pilot-readiness" className="rounded-lg border border-subtle bg-card px-3 py-2 text-sm text-accent hover:bg-slate-50">治理状态</Link>
        </PermissionGate>
      } />

      {/* 错误提示 */}
      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700 flex items-center gap-2">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      {/* 5 段流水线状态卡 */}
      <div>
        <h2 className="text-sm font-medium text-slate-700 mb-2 flex items-center gap-2">
          <span>5 段流水线状态</span>
          {loading && <Loader2 className="h-3.5 w-3.5 animate-spin text-slate-400" />}
        </h2>
        {stages === null ? (
          <Skeleton className="h-32" />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            {stages.map((s) => {
              const meta = STAGE_META[s.key];
              const Icon = meta.icon;
              return (
                <button
                  key={s.key}
                  onClick={() => navigate(s.link)}
                  className={`text-left rounded-lg border p-3 hover:shadow-md transition ${STATUS_CLS[s.status]}`}
                >
                  <div className="flex items-center justify-between mb-2">
                    <div className="flex items-center gap-1.5">
                      <Icon className={`h-4 w-4 ${STATUS_TEXT_CLS[s.status]}`} />
                      <span className={`text-sm font-medium ${STATUS_TEXT_CLS[s.status]}`}>
                        {meta.label}
                      </span>
                    </div>
                    {s.status === 'PASS' && <CheckCircle2 className="h-4 w-4 text-emerald-600" />}
                    {s.status === 'WARN' && <AlertCircle className="h-4 w-4 text-amber-600" />}
                    {s.status === 'FAIL' && <AlertCircle className="h-4 w-4 text-rose-600" />}
                    {s.status === 'RUNNING' && <Loader2 className="h-4 w-4 text-blue-600 animate-spin" />}
                  </div>
                  <div className="text-2xl font-semibold text-slate-900">{s.metric}</div>
                  <div className="text-xs text-slate-500 mt-1 flex items-center gap-1">
                    <span className={`font-medium ${STATUS_TEXT_CLS[s.status]}`}>
                      {STATUS_LABEL[s.status]}
                    </span>
                    {s.detail && <span>· {s.detail}</span>}
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* 中间双栏：合并待办（防过载 · G-2）+ 最近活动 */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        {/* 合并待办（60% · 同主体合并 + 优先级 + 阀门） */}
        <div className="lg:col-span-3">
          {todos === null ? (
            <Skeleton className="h-32" />
          ) : (
            <MergedTodosCard todos={todos} />
          )}
          {todos !== null && todoTotal > TODO_SIZE && (
            <div className="mt-3 flex items-center justify-between text-sm text-slate-500">
              <span>共 {todoTotal} 条 · 第 {todoPage}/{Math.max(1, Math.ceil(todoTotal / TODO_SIZE))} 页</span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={todoPage <= 1}
                  onClick={() => goTodoPage(todoPage - 1)}
                  className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40 hover:bg-slate-50"
                >
                  上一页
                </button>
                <button
                  type="button"
                  disabled={todoPage >= Math.ceil(todoTotal / TODO_SIZE)}
                  onClick={() => goTodoPage(todoPage + 1)}
                  className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40 hover:bg-slate-50"
                >
                  下一页
                </button>
              </div>
            </div>
          )}
        </div>

        {/* 最近活动（40%） */}
        <div className="lg:col-span-2">
          <h2 className="text-sm font-medium text-slate-700 mb-2 flex items-center gap-2">
            <TrendingUp className="h-4 w-4" />
            <span>最近活动</span>
          </h2>
          <div className="rounded-lg border border-slate-200 bg-white">
            {activities === null ? (
              <Skeleton className="h-32" />
            ) : activities.length === 0 ? (
              <div className="p-6 text-center text-sm text-slate-500">无活动</div>
            ) : (
              <ul className="divide-y divide-slate-100">
                {activities.slice(0, 8).map((act) => (
                  <li key={act.id} className="px-4 py-2.5">
                    <div className="text-sm text-slate-800">
                      <span className="font-medium">{act.actor}</span>{' '}
                      <span className="text-slate-500">{act.action}</span>{' '}
                      <span>{act.target}</span>
                    </div>
                    <div className="text-xs text-slate-400 mt-0.5">{act.occurred_at}</div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>

      {/* 最近项目 */}
      <div>
        <h2 className="text-sm font-medium text-slate-700 mb-2 flex items-center gap-2">
          <span>最近项目</span>
        </h2>
        {projects === null ? (
          <Skeleton className="h-24" />
        ) : projects.length === 0 ? (
          <div className="rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
            暂无项目
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {projects.slice(0, 3).map((p) => (
              <button
                key={p.id}
                onClick={() => navigate(p.link)}
                className="text-left rounded-lg border border-slate-200 bg-white p-3 hover:shadow-md transition"
              >
                <div className="flex items-center justify-between">
                  <div className="text-sm font-medium text-slate-900 truncate">{p.name}</div>
                  <span
                    className={`text-2xs px-1.5 py-0.5 rounded ${
                      p.status === 'ACTIVE'
                        ? 'bg-emerald-50 text-emerald-700'
                        : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    {p.status}
                  </span>
                </div>
                <div className="text-xs text-slate-500 mt-1">
                  {p.code} · {p.todo_count} 个待办
                </div>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
