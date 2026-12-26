// V2.0 我的待办页面
// 调用 GET /tasks/my-todos，展示待办列表（类型/截止/优先级/操作）
import { useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Filter,
  ListTodo,
  Zap,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Skeleton } from '@/components/Skeleton';
import { api } from '@/services/api';
import { useAppStore } from '@/store/appStore';
import { useProjectSchema } from '@/services/projectSchema';
import { SlaCountdown } from '@/components/SlaCountdown';

interface TodoTask {
  id: string;
  workflow_id?: string;
  case_id?: string;
  assignee: string;
  action: string;
  status: string;
  priority?: string;
  due_at?: string;
  created_at?: string;
  payload?: Record<string, unknown>;
  workflow_state?: string;
  workflow_escalated?: boolean;
}

// 动作类型映射
const ACTION_LABELS: Record<string, { label: string; icon: string; color: string }> = {
  FEEDBACK: { label: '反馈', icon: '💬', color: 'bg-blue-50 text-blue-700 border-blue-200' },
  APPEAL: { label: '申诉', icon: '⚖️', color: 'bg-orange-50 text-orange-700 border-orange-200' },
  APPROVE: { label: '审批', icon: '✅', color: 'bg-green-50 text-green-700 border-green-200' },
  REVIEW: { label: '复核', icon: '🔍', color: 'bg-purple-50 text-purple-700 border-purple-200' },
  ESCALATE: { label: '升级', icon: '🔺', color: 'bg-red-50 text-red-700 border-red-200' },
  URGE: { label: '催办', icon: '🔔', color: 'bg-yellow-50 text-yellow-700 border-yellow-200' },
  ARCHIVE: { label: '归档', icon: '📦', color: 'bg-slate-50 text-slate-700 border-slate-200' },
};

// 工作流状态标签
function workflowStateLabel(state?: string): string {
  const map: Record<string, string> = {
    DRAFT: '草稿',
    DATA_READY: '数据就绪',
    DIAGNOSED: '已诊断',
    PUBLISHED: '已发布',
    FEEDBACK_PENDING: '待反馈',
    PLAN_PENDING: '待改进',
    APPROVAL_PENDING: '待审批',
    IN_PROGRESS: '执行中',
    REVIEW_PENDING: '待复核',
    CLOSED: '已关闭',
    PARTIAL: '部分完成',
    UNRESOLVED: '未解决',
  };
  return state ? (map[state] || state) : '—';
}

// 优先级样式
function priorityBadge(priority?: string): string {
  if (priority === 'P0' || priority === 'HIGH') return 'bg-red-100 text-red-700 border-red-200';
  if (priority === 'P1' || priority === 'MEDIUM') return 'bg-yellow-100 text-yellow-700 border-yellow-200';
  return 'bg-slate-100 text-slate-600 border-slate-200';
}

type StatusFilter = 'PENDING' | 'ALL' | 'DONE';

export default function MyTodosPage() {
  const navigate = useNavigate();
  const selectedProjectId = useAppStore((s) => s.selectedProjectId);
  const { schema } = useProjectSchema();
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('PENDING');
  const [pagination, setPagination] = useState({ projectId: selectedProjectId, statusFilter, page: 1 });
  const page = pagination.projectId === selectedProjectId && pagination.statusFilter === statusFilter ? pagination.page : 1;
  const PAGE_SIZE = 20;

  const query = useQuery({
    queryKey: ['tasks', 'my-todos', selectedProjectId, statusFilter, page],
    queryFn: () => {
      const params: Record<string, unknown> = { page, size: PAGE_SIZE };
      if (statusFilter === 'PENDING') params.status_filter = 'PENDING';
      else if (statusFilter === 'DONE') params.status_filter = 'DONE';
      if (selectedProjectId) params.project_id = selectedProjectId;
      return api.tasks.myTodos(params);
    },
    placeholderData: (previous, previousQuery) =>
      previousQuery?.queryKey[2] === selectedProjectId && previousQuery?.queryKey[3] === statusFilter
        ? keepPreviousData(previous)
        : undefined,
  });

  const tasks = (query.data?.items ?? []) as unknown as TodoTask[];
  const total = query.data?.total ?? 0;
  const loading = query.isPending;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const goPage = (p: number) => {
    if (p >= 1 && p <= totalPages) setPagination({ projectId: selectedProjectId, statusFilter, page: p });
  };

  // 统计
  const pendingCount = tasks.filter((t) => t.status === 'PENDING').length;
  const overdueCount = tasks.filter((t) => {
    if (t.status !== 'PENDING' || !t.due_at) return false;
    return new Date(t.due_at) < new Date();
  }).length;
  const escalatedCount = tasks.filter((t) => t.workflow_escalated).length;

  // 按优先级排序：P0 > P1 > 其他
  const sortedTasks = [...tasks].sort((a, b) => {
    const pa = a.priority === 'P0' ? 0 : a.priority === 'P1' ? 1 : 2;
    const pb = b.priority === 'P0' ? 0 : b.priority === 'P1' ? 1 : 2;
    if (pa !== pb) return pa - pb;
    // 同优先级按截止日期排
    if (a.due_at && b.due_at) return new Date(a.due_at).getTime() - new Date(b.due_at).getTime();
    return 0;
  });

  const handleTaskClick = (task: TodoTask) => {
    if (task.case_id) {
      navigate(`/cases/${task.case_id}`);
    } else if (task.workflow_id) {
      navigate(`/workflows?highlight=${task.workflow_id}`);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={
          <span className="inline-flex items-center gap-2">
            我的待办
            {selectedProjectId && (
              <span className="text-sm font-normal text-slate-500">
                ({schema?.project_type ?? selectedProjectId})
              </span>
            )}
          </span>
        }
        description="当前需要处理的所有任务，包含反馈/申诉/审批/催办等"
      />
      {query.isError && (
        <p role="alert" className="text-sm text-rose-700">加载待办失败，请稍后重试。</p>
      )}

      {/* 统计卡片 */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <div className="surface-card p-4 flex items-center gap-3">
          <div className="h-10 w-10 rounded-full bg-blue-50 flex items-center justify-center">
            <ListTodo className="h-5 w-5 text-blue-600" />
          </div>
          <div>
            <div className="text-2xl font-bold text-slate-900">{total}</div>
            <div className="text-xs text-slate-500">总任务</div>
          </div>
        </div>
        <div className="surface-card border-orange-200 p-4 flex items-center gap-3">
          <div className="h-10 w-10 rounded-full bg-orange-50 flex items-center justify-center">
            <Clock className="h-5 w-5 text-orange-600" />
          </div>
          <div>
            <div className="text-2xl font-bold text-orange-700">{pendingCount}</div>
            <div className="text-xs text-slate-500">待处理</div>
          </div>
        </div>
        <div className="surface-card border-red-200 p-4 flex items-center gap-3">
          <div className="h-10 w-10 rounded-full bg-red-50 flex items-center justify-center">
            <AlertCircle className="h-5 w-5 text-red-600" />
          </div>
          <div>
            <div className="text-2xl font-bold text-red-700">{overdueCount}</div>
            <div className="text-xs text-slate-500">已逾期</div>
          </div>
        </div>
        <div className="surface-card border-purple-200 p-4 flex items-center gap-3">
          <div className="h-10 w-10 rounded-full bg-purple-50 flex items-center justify-center">
            <Zap className="h-5 w-5 text-purple-600" />
          </div>
          <div>
            <div className="text-2xl font-bold text-purple-700">{escalatedCount}</div>
            <div className="text-xs text-slate-500">已升级</div>
          </div>
        </div>
      </div>

      {/* 筛选 */}
      <div className="flex items-center gap-2">
        <Filter className="h-4 w-4 text-slate-400" />
        {([
          { key: 'PENDING' as StatusFilter, label: '待处理' },
          { key: 'ALL' as StatusFilter, label: '全部' },
          { key: 'DONE' as StatusFilter, label: '已完成' },
        ]).map((f) => (
          <button
            key={f.key}
            onClick={() => setStatusFilter(f.key)}
            className={`px-3 py-1 rounded-full text-sm border transition-colors ${
              statusFilter === f.key
                ? 'bg-blue-50 text-blue-700 border-blue-200'
                : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

      {/* 列表 */}
      {loading ? (
        <div className="space-y-3">
          <Skeleton variant="card" height={72} />
          <Skeleton variant="card" height={72} />
          <Skeleton variant="card" height={72} />
        </div>
      ) : sortedTasks.length === 0 ? (
        <div className="text-center py-12 text-slate-400">
          <CheckCircle2 className="h-12 w-12 mx-auto mb-3 opacity-30" />
          <p>暂无待办任务</p>
        </div>
      ) : (
        <div className="space-y-2">
          {sortedTasks.map((task) => {
            const actionInfo = ACTION_LABELS[task.action] || {
              label: task.action || '任务',
              icon: '📋',
              color: 'bg-slate-50 text-slate-700 border-slate-200',
            };
            const isOverdue = task.status === 'PENDING' && task.due_at && new Date(task.due_at) < new Date();

            return (
              <div
                key={task.id}
                onClick={() => handleTaskClick(task)}
                className={`bg-white rounded-lg border p-4 hover:shadow-md transition-shadow cursor-pointer ${
                  isOverdue ? 'border-red-300 bg-red-50/30' : 'border-slate-200'
                }`}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    {/* 动作类型 */}
                    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border ${actionInfo.color}`}>
                      {actionInfo.icon} {actionInfo.label}
                    </span>
                    {/* 优先级 */}
                    {task.priority && (
                      <span className={`inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium border ${priorityBadge(task.priority)}`}>
                        {task.priority}
                      </span>
                    )}
                    {/* 升级标识 */}
                    {task.workflow_escalated && (
                      <span className="inline-flex items-center gap-1 text-xs text-red-600 bg-red-50 px-1.5 py-0.5 rounded">
                        <Zap className="h-3 w-3" /> 已升级
                      </span>
                    )}
                    {/* 逾期标识 */}
                    {isOverdue && (
                      <span className="inline-flex items-center gap-1 text-xs text-red-600 bg-red-50 px-1.5 py-0.5 rounded">
                        <AlertCircle className="h-3 w-3" /> 逾期
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-3">
                    {/* 工作流状态 */}
                    <span className="text-xs text-slate-500">
                      {workflowStateLabel(task.workflow_state)}
                    </span>
                    {/* 截止日期（SLA 倒计时 C3 阶段） */}
                    {task.due_at && (
                      <span className="flex items-center gap-1">
                        <SlaCountdown dueAt={task.due_at} size="sm" />
                      </span>
                    )}
                  </div>
                </div>
                {/* 底部信息 */}
                <div className="mt-2 flex items-center gap-4 text-xs text-slate-400">
                  <span>任务ID: {task.id.slice(0, 12)}</span>
                  {task.case_id && <span>诊断卡: {task.case_id.slice(0, 16)}</span>}
                  {task.created_at && <span>创建: {new Date(task.created_at).toLocaleDateString('zh-CN')}</span>}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* 分页控件 */}
      {!loading && total > PAGE_SIZE && (
        <div className="flex items-center justify-between text-sm text-slate-500 mt-4">
          <span>共 {total} 条 · 第 {page}/{totalPages} 页</span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => goPage(page - 1)}
              className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40 hover:bg-slate-50"
            >
              上一页
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => goPage(page + 1)}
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
