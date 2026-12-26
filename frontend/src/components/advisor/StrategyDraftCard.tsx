// 策略 AI 助手 - 草稿展示卡
// 展示 strategy_advisor Skill 返回的策略 + 动作序列草稿
import { Mail, MessageSquare, Webhook, Edit3, ListChecks } from 'lucide-react';

import type { AdvisorResponse, StrategyAdvisorDraft } from '@/types';

const ACTION_ICON: Record<string, React.ReactNode> = {
  EMAIL: <Mail className="h-3.5 w-3.5" />,
  SMS: <MessageSquare className="h-3.5 w-3.5" />,
  HOOK: <Webhook className="h-3.5 w-3.5" />,
  UPDATE_FIELD: <Edit3 className="h-3.5 w-3.5" />,
  CREATE_TASK: <ListChecks className="h-3.5 w-3.5" />,
};

const ACTION_LABEL: Record<string, string> = {
  EMAIL: '发送邮件',
  SMS: '发送短信',
  HOOK: '调用接口',
  UPDATE_FIELD: '更新字段',
  CREATE_TASK: '创建任务',
};

export function StrategyDraftCard({ resp }: { resp: AdvisorResponse }) {
  const draft = resp.draft as StrategyAdvisorDraft;
  const actions = draft.actions ?? [];
  const existing = (resp.context?.existing_strategies as Array<Record<string, unknown>>) ?? [];
  const suggestedTemplate = resp.context?.suggested_template as Record<string, unknown> | null;

  return (
    <div className="space-y-3">
      <div className="rounded-md border border-slate-200 bg-white p-3">
        <div className="text-2xs font-semibold text-slate-500 uppercase tracking-wide mb-2">
          策略草稿
        </div>
        <div className="grid grid-cols-2 gap-2 text-sm">
          <div>
            <div className="text-2xs text-slate-500">策略名</div>
            <div className="text-slate-800">{draft.strategy_name || '—'}</div>
          </div>
          <div>
            <div className="text-2xs text-slate-500">触发灯色</div>
            <div className="text-slate-800">{draft.trigger_color || '—'}</div>
          </div>
        </div>
      </div>

      {actions.length > 0 && (
        <div className="rounded-md border border-slate-200 bg-white p-3">
          <div className="text-2xs font-semibold text-slate-500 uppercase tracking-wide mb-2">
            动作序列 ({actions.length})
          </div>
          <ol className="space-y-2">
            {actions.map((a, i) => (
              <li key={i} className="flex items-start gap-2 border-l-2 border-blue-200 pl-2">
                <span className="shrink-0 w-5 h-5 rounded-full bg-blue-100 text-blue-700 text-2xs flex items-center justify-center font-semibold">
                  {i + 1}
                </span>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-1.5 text-sm text-slate-700">
                    {ACTION_ICON[a.type] ?? <ListChecks className="h-3.5 w-3.5" />}
                    <span className="font-medium">{ACTION_LABEL[a.type] ?? a.type}</span>
                    {a.target && (
                      <span className="text-2xs text-slate-500">→ {String(a.target)}</span>
                    )}
                  </div>
                  {a.params && (
                    <code className="block mt-1 text-2xs px-2 py-1 bg-slate-50 rounded font-mono text-slate-600 overflow-x-auto">
                      {JSON.stringify(a.params, null, 2)}
                    </code>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </div>
      )}

      {suggestedTemplate && (
        <div className="rounded-md bg-emerald-50 border border-emerald-200 px-3 py-2 text-sm text-emerald-800">
          建议复用审批流模板：<strong>{String(suggestedTemplate.name ?? suggestedTemplate.code ?? '?')}</strong>
        </div>
      )}

      {existing.length > 0 && (
        <details className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-sm">
          <summary className="text-2xs font-semibold text-slate-500 uppercase tracking-wide cursor-pointer">
            现有策略参考 ({existing.length})
          </summary>
          <ul className="mt-1 space-y-0.5 text-2xs text-slate-600">
            {existing.slice(0, 5).map((s, i) => (
              <li key={i} className="truncate">
                · {String(s.name ?? s.code ?? JSON.stringify(s))}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

export default StrategyDraftCard;
