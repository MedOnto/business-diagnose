// 集团业务诊断 - 状态机时间线组件
// 横向 10 节点主流程 + 5 个分支状态底部展示
import { memo, useMemo } from 'react';
import { motion } from 'framer-motion';
import { CheckCircle, Clock, AlertTriangle, TrendingUp } from 'lucide-react';
import type { WorkflowState } from '@/types';

export interface WorkflowTimelineProps {
  currentState: WorkflowState;
  slaDeadline?: string;
  escalated?: boolean;
  history?: { from: string; to: string; at: string; actor?: string }[];
}

// 主流程节点顺序
const MAIN_FLOW: WorkflowState[] = [
  'DRAFT',
  'DATA_READY',
  'DIAGNOSED',
  'PUBLISHED',
  'FEEDBACK_PENDING',
  'PLAN_PENDING',
  'APPROVAL_PENDING',
  'IN_PROGRESS',
  'REVIEW_PENDING',
  'CLOSED',
];

// 分支状态
const BRANCH_STATES: WorkflowState[] = [
  'DATA_BLOCKED',
  'PARTIAL',
  'UNRESOLVED',
  'ESCALATED',
  'CANCELLED',
];

// 中文标签
const STATE_LABELS: Record<WorkflowState, string> = {
  DRAFT: '草稿',
  DATA_READY: '数据就绪',
  DATA_BLOCKED: '数据阻塞',
  DIAGNOSED: '已诊断',
  PUBLISHED: '已发布',
  FEEDBACK_PENDING: '待反馈',
  PLAN_PENDING: '待计划',
  APPROVAL_PENDING: '待审批',
  IN_PROGRESS: '进行中',
  REVIEW_PENDING: '待复核',
  CLOSED: '已关闭',
  PARTIAL: '部分完成',
  UNRESOLVED: '未解决',
  ESCALATED: '已升级',
  CANCELLED: '已取消',
};

// 分支状态样式（仅分支状态需要）
const BRANCH_STYLES: Partial<Record<WorkflowState, string>> = {
  DATA_BLOCKED: 'bg-slate-100 text-slate-600 border-slate-300',
  PARTIAL: 'bg-yellow-50 text-yellow-700 border-yellow-300',
  UNRESOLVED: 'bg-orange-50 text-orange-700 border-orange-300',
  ESCALATED: 'bg-red-50 text-red-700 border-red-300',
  CANCELLED: 'bg-slate-100 text-slate-500 border-slate-300',
};

// 默认分支样式（未配置时使用）
const DEFAULT_BRANCH_STYLE = 'bg-slate-100 text-slate-500 border-slate-300';

// 计算 SLA 剩余时间
function computeSlaRemaining(deadline: string): { text: string; overdue: boolean } {
  const target = new Date(deadline).getTime();
  if (Number.isNaN(target)) return { text: '—', overdue: false };
  const now = Date.now();
  const diff = target - now;
  if (diff <= 0) return { text: '已超时', overdue: true };
  const hours = Math.floor(diff / (1000 * 60 * 60));
  const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
  if (hours >= 24) {
    const days = Math.floor(hours / 24);
    return { text: `剩余 ${days} 天 ${hours % 24} 小时`, overdue: false };
  }
  if (hours > 0) return { text: `剩余 ${hours} 小时 ${minutes} 分`, overdue: false };
  return { text: `剩余 ${minutes} 分钟`, overdue: false };
}

// 状态机时间线
export const WorkflowTimeline = memo(function WorkflowTimeline({
  currentState,
  slaDeadline,
  escalated = false,
  history,
}: WorkflowTimelineProps) {
  // 当前节点在主流程中的位置
  const currentIndex = useMemo(() => MAIN_FLOW.indexOf(currentState), [currentState]);
  const inMainFlow = currentIndex >= 0;

  // SLA 剩余
  const sla = useMemo(() => {
    if (!slaDeadline) return null;
    return computeSlaRemaining(slaDeadline);
  }, [slaDeadline]);

  return (
    <div
      className={`bg-white rounded-lg border p-4 ${
        escalated ? 'border-red-300 ring-2 ring-red-100' : 'border-slate-200'
      }`}
    >
      {/* 顶部：升级提示 + SLA */}
      <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
        <div className="flex items-center gap-2">
          {escalated && (
            <span className="inline-flex items-center gap-1 text-xs text-red-700 bg-red-50 border border-red-200 rounded-full px-2 py-0.5">
              <TrendingUp className="h-3 w-3" />
              已升级
            </span>
          )}
        </div>
        {sla && (
          <div
            className={`inline-flex items-center gap-1 text-xs px-2 py-1 rounded-full border ${
              sla.overdue
                ? 'bg-red-50 text-red-700 border-red-200'
                : 'bg-blue-50 text-blue-700 border-blue-200'
            }`}
          >
            <Clock className="h-3 w-3" />
            {sla.text}
          </div>
        )}
      </div>

      {/* 主流程时间线 */}
      <div className="relative overflow-x-auto pb-2">
        <div className="flex items-center min-w-[800px]">
          {MAIN_FLOW.map((state, idx) => {
            const isPast = inMainFlow && idx < currentIndex;
            const isCurrent = state === currentState;
            return (
              <div key={state} className="flex items-center flex-1 last:flex-none">
                {/* 节点 */}
                <div className="flex flex-col items-center gap-1.5 relative z-10">
                  <motion.div
                    initial={false}
                    animate={
                      isCurrent
                        ? { scale: [1, 1.08, 1] }
                        : { scale: 1 }
                    }
                    transition={
                      isCurrent
                        ? { duration: 1.6, repeat: Infinity, ease: 'easeInOut' }
                        : { duration: 0 }
                    }
                    className={`flex items-center justify-center h-8 w-8 rounded-full border-2 ${
                      isPast
                        ? 'bg-blue-500 text-white border-blue-500'
                        : isCurrent
                        ? 'bg-blue-600 text-white border-blue-600 ring-4 ring-blue-200'
                        : 'bg-slate-100 text-slate-400 border-slate-200'
                    }`}
                  >
                    {isPast ? (
                      <CheckCircle className="h-4 w-4" />
                    ) : isCurrent ? (
                      <motion.span
                        className="h-2 w-2 rounded-full bg-white"
                        animate={{ opacity: [1, 0.5, 1] }}
                        transition={{ duration: 1.2, repeat: Infinity }}
                      />
                    ) : (
                      <span className="text-xs font-medium">{idx + 1}</span>
                    )}
                  </motion.div>
                  <span
                    className={`text-2xs whitespace-nowrap ${
                      isCurrent
                        ? 'text-blue-700 font-medium'
                        : isPast
                        ? 'text-slate-600'
                        : 'text-slate-400'
                    }`}
                  >
                    {STATE_LABELS[state]}
                  </span>
                </div>
                {/* 连接线 */}
                {idx < MAIN_FLOW.length - 1 && (
                  <div className="flex-1 h-0.5 mx-1 -mt-5 relative">
                    <div
                      className={`absolute inset-0 ${
                        inMainFlow && idx < currentIndex ? 'bg-blue-500' : 'bg-slate-200'
                      }`}
                    />
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* 分支状态 */}
      {(currentState === 'DATA_BLOCKED' ||
        currentState === 'PARTIAL' ||
        currentState === 'UNRESOLVED' ||
        currentState === 'ESCALATED' ||
        currentState === 'CANCELLED') && (
        <div className="mt-4 pt-4 border-t border-slate-100">
          <div className="text-xs text-slate-500 mb-2 flex items-center gap-1">
            <AlertTriangle className="h-3 w-3" />
            分支状态
          </div>
          <div className="flex flex-wrap gap-2">
            {BRANCH_STATES.map((state) => {
              const active = state === currentState;
              return (
                <span
                  key={state}
                  className={`text-xs px-2 py-1 border rounded-full ${
                    active
                      ? BRANCH_STYLES[state] ?? DEFAULT_BRANCH_STYLE
                      : 'bg-white text-slate-400 border-slate-200'
                  }`}
                >
                  {STATE_LABELS[state]}
                </span>
              );
            })}
          </div>
        </div>
      )}

      {/* 历史轨迹 */}
      {history && history.length > 0 && (
        <div className="mt-4 pt-4 border-t border-slate-100">
          <div className="text-xs text-slate-500 mb-2">状态变迁</div>
          <div className="space-y-1">
            {history.map((h, idx) => (
              <div key={idx} className="text-xs text-slate-600 flex items-center gap-2">
                <span className="text-slate-500">{new Date(h.at).toLocaleString()}</span>
                <span>{STATE_LABELS[h.from as WorkflowState] ?? h.from}</span>
                <span className="text-slate-400">→</span>
                <span className="font-medium">
                  {STATE_LABELS[h.to as WorkflowState] ?? h.to}
                </span>
                {h.actor && <span className="text-slate-400">（{h.actor}）</span>}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
});
