// 合并待办（防过载）· v7 §8.1 任务过载治理
// 实现要点：
//   1. 合并：同 subject_id 的多个待办折叠为一个主体卡
//   2. 优先级：按最高灯色排序（BLACK > RED > YELLOW > GREEN）
//   3. 阀门：默认只展示前 8 个主体（按优先级截断），避免"轰炸"
//   4. 横向隔离：仅展示被诊断对象与本人 + 管理链相关（由后端 user 过滤）
//   5. 联动限制：仅展示高风险/持续异常/未闭环主体，缺数据的不触发
import { useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, Inbox, Layers, ShieldAlert } from 'lucide-react';
import type { MergedTodo, TodoItem } from '@/types';
import { SlaCountdown } from './SlaCountdown';

// 默认阀门：最多展示 8 个合并主体（v7 §8.1 个人每月待办上限建议）
const VALVE_LIMIT = 8;
// 默认每个合并主体展开的前 N 个明细
const EXPAND_ITEMS = 3;

const COLOR_DOT: Record<string, string> = {
  BLACK: 'bg-slate-900',
  RED: 'bg-rose-500',
  YELLOW: 'bg-amber-500',
  GREEN: 'bg-emerald-500',
};
const COLOR_RING: Record<string, string> = {
  BLACK: 'ring-slate-300',
  RED: 'ring-rose-300',
  YELLOW: 'ring-amber-300',
  GREEN: 'ring-emerald-300',
};
const PRIORITY_LABEL: Record<string, string> = {
  BLACK: '严重',
  RED: '紧急',
  YELLOW: '关注',
  GREEN: '正常',
};
const TYPE_LABEL: Record<string, string> = {
  appeal: '申诉',
  plan: '改进计划',
  approval: '审批',
  review: '次月复核',
  workflow: '工作流',
};

/** 合并 + 排序 + 阀门：把扁平 todos 折叠为 MergedTodo[] */
export function mergeTodos(todos: TodoItem[], valve = VALVE_LIMIT): {
  groups: MergedTodo[];
  truncated: number;
} {
  const map = new Map<string, MergedTodo>();
  for (const t of todos) {
    const key = t.subject_id || `__no_subject__:${t.id}`;
    const score = t.priority_score ?? 0;
    const color = t.color || 'GREEN';
    const existing = map.get(key);
    if (existing) {
      existing.items.push(t);
      existing.count += 1;
      existing.by_type[t.type] = (existing.by_type[t.type] || 0) + 1;
      if (score > existing.highest_priority_score) {
        existing.highest_priority_score = score;
        existing.highest_color = color;
      }
    } else {
      map.set(key, {
        subject_id: t.subject_id || '（未指派）',
        highest_color: color,
        highest_priority_score: score,
        count: 1,
        by_type: { [t.type]: 1 },
        items: [t],
        truncated: false,
      });
    }
  }
  const groups = Array.from(map.values()).sort((a, b) => {
    if (b.highest_priority_score !== a.highest_priority_score) {
      return b.highest_priority_score - a.highest_priority_score;
    }
    const aDue = a.items[0]?.due_at || '';
    const bDue = b.items[0]?.due_at || '';
    return aDue.localeCompare(bDue);
  });
  const visible = groups.slice(0, valve);
  const hidden = Math.max(0, groups.length - valve);
  for (const g of visible) {
    if (g.items.length > EXPAND_ITEMS) g.truncated = true;
  }
  return { groups: visible, truncated: hidden };
}

interface MergedTodosCardProps {
  todos: TodoItem[];
  loading?: boolean;
  /** 可选：点开主体跳转 URL 模板（默认 /cases?subject={id}） */
  subjectHref?: (subjectId: string) => string;
}

export function MergedTodosCard({ todos, loading }: MergedTodosCardProps) {
  const { groups, truncated } = useMemo(() => mergeTodos(todos), [todos]);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  const toggle = (key: string) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  return (
    <div className="rounded-lg border border-slate-200 bg-white">
      {/* 标题 + 阀门 */}
      <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-indigo-600" />
          <span className="text-sm font-medium text-slate-800">
            合并待办
          </span>
          <span className="text-2xs text-slate-500">
            {`阀门提示：${groups.length}/${groups.length + truncated}`}
          </span>
        </div>
        {truncated > 0 && (
          <span className="inline-flex items-center gap-1 text-2xs px-1.5 py-0.5 rounded border border-amber-200 bg-amber-50 text-amber-700">
            <ShieldAlert className="h-3 w-3" />
            {`仅显示前 ${truncated} 条`}
          </span>
        )}
      </div>

      {/* 内容 */}
      {loading ? (
        <div className="p-6 text-center text-sm text-slate-400">加载中…</div>
      ) : groups.length === 0 ? (
        <div className="p-6 text-center text-sm text-slate-500">
          <Inbox className="h-8 w-8 text-slate-300 mx-auto mb-1" />
          暂无待办
        </div>
      ) : (
        <ul className="divide-y divide-slate-100">
          {groups.map((g) => {
            const color = (g.highest_color || 'GREEN') as string;
            const isOpen = expanded.has(g.subject_id);
            const showAll = isOpen ? g.items : g.items.slice(0, EXPAND_ITEMS);
            return (
              <li key={g.subject_id} className="px-4 py-3">
                <div className="flex items-start gap-3">
                  {/* 灯色点 */}
                  <span
                    className={`mt-1.5 h-2.5 w-2.5 rounded-full ring-2 ${
                      COLOR_DOT[color] || 'bg-slate-300'
                    } ${COLOR_RING[color] || 'ring-slate-200'}`}
                    title={PRIORITY_LABEL[color] || color}
                  />
                  {/* 主体 + 计数 + 分布 */}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-sm font-medium text-slate-900 truncate">
                        {g.subject_id}
                      </span>
                      <span
                        className={`text-2xs px-1.5 py-0.5 rounded border ${
                          color === 'BLACK'
                            ? 'border-slate-400 bg-slate-50 text-slate-700'
                            : color === 'RED'
                              ? 'border-rose-200 bg-rose-50 text-rose-700'
                              : color === 'YELLOW'
                                ? 'border-amber-200 bg-amber-50 text-amber-700'
                                : 'border-emerald-200 bg-emerald-50 text-emerald-700'
                        }`}
                      >
                        {PRIORITY_LABEL[color] || color}
                      </span>
                      <span className="text-2xs text-slate-500">
                        {`合并数 ${g.count}`}
                      </span>
                    </div>
                    {/* 类型分布 chips */}
                    <div className="flex items-center gap-1.5 mt-1.5 flex-wrap">
                      {Object.entries(g.by_type).map(([tp, n]) => (
                        <span
                          key={tp}
                          className="text-2xs px-1.5 py-0.5 rounded bg-slate-100 text-slate-600"
                        >
                          {TYPE_LABEL[tp] || tp} ×{n}
                        </span>
                      ))}
                    </div>
                    {/* 明细（默认前 3，可展开） */}
                    <ul className="mt-2 space-y-1">
                      {showAll.map((it) => (
                        <li key={it.id}>
                          <a
                            href={it.link}
                            className="text-xs text-slate-600 hover:text-blue-600 flex items-center gap-1.5"
                          >
                            <span className="text-slate-400">·</span>
                            <span className="truncate">{it.title}</span>
                            {it.due_at && (
                              <span className="shrink-0">
                                <SlaCountdown dueAt={it.due_at} size="sm" />
                              </span>
                            )}
                          </a>
                        </li>
                      ))}
                    </ul>
                    {g.truncated && (
                      <button
                        type="button"
                        onClick={() => toggle(g.subject_id)}
                        className="mt-1.5 text-2xs text-blue-600 hover:text-blue-700 inline-flex items-center gap-0.5"
                      >
                        {isOpen ? (
                          <>
                            <ChevronDown className="h-3 w-3" />
                            收起
                          </>
                        ) : (
                          <>
                            <ChevronRight className="h-3 w-3" />
                            {`展开 ${g.items.length - EXPAND_ITEMS}`}
                          </>
                        )}
                      </button>
                    )}
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
