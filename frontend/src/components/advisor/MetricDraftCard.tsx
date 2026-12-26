// 指标 AI 助手 - 草稿展示卡
// 展示 metric_advisor Skill 返回的指标定义草稿（含阈值、域、范围）
import { CheckCircle2, Circle } from 'lucide-react';

import type { AdvisorResponse, MetricAdvisorDraft } from '@/types';

export function MetricDraftCard({ resp }: { resp: AdvisorResponse }) {
  const draft = resp.draft as MetricAdvisorDraft;
  const similar = (resp.context?.similar_metrics as Array<Record<string, unknown>>) ?? [];
  const existing = (resp.context?.existing_metrics as Array<Record<string, unknown>>) ?? [];

  return (
    <div className="rounded-md border border-slate-200 bg-white p-3 space-y-2">
      <div className="text-2xs font-semibold text-slate-500 uppercase tracking-wide">
        指标定义草稿
      </div>
      <div className="grid grid-cols-2 gap-2 text-sm">
        <Field label="指标名" value={draft.metric_name} />
        <Field label="所属域" value={draft.domain} />
        <Field label="单位" value={draft.unit} />
        <Field label="表达式" value={draft.expression} mono />
      </div>
      <div className="grid grid-cols-3 gap-2 text-sm">
        <ThresholdField color="yellow" label="黄牌阈值" value={draft.yellow_threshold} />
        <ThresholdField color="red" label="红牌阈值" value={draft.red_threshold} />
        <ThresholdField color="black" label="黑牌阈值" value={draft.black_threshold} />
      </div>
      {draft.scope_filter && (
        <div className="text-sm">
          <span className="text-slate-500 text-2xs">适用范围：</span>
          <code className="ml-1 text-2xs px-1.5 py-0.5 bg-slate-100 rounded text-slate-700">
            {JSON.stringify(draft.scope_filter)}
          </code>
        </div>
      )}
      {draft.description && (
        <p className="text-sm text-slate-700 leading-relaxed">{draft.description}</p>
      )}

      {similar.length > 0 && (
        <div className="pt-2 border-t border-slate-100">
          <div className="text-2xs font-semibold text-amber-700 mb-1 flex items-center gap-1">
            <Circle className="h-3 w-3" />
            检测到已有相似指标，请考虑复用
          </div>
          <ul className="space-y-0.5 text-2xs text-slate-600">
            {similar.slice(0, 3).map((m, i) => (
              <li key={i} className="truncate">
                · {String(m.name ?? m.metric_code ?? JSON.stringify(m))}
              </li>
            ))}
          </ul>
        </div>
      )}
      {existing.length > 0 && similar.length === 0 && (
        <div className="pt-2 border-t border-slate-100 text-2xs text-slate-500">
          <CheckCircle2 className="h-3 w-3 inline mr-1 text-emerald-500" />
          现有 {existing.length} 个指标，未发现重复
        </div>
      )}
    </div>
  );
}

function Field({ label, value, mono }: { label: string; value?: string | null; mono?: boolean }) {
  return (
    <div>
      <div className="text-2xs text-slate-500">{label}</div>
      <div className={`text-slate-800 ${mono ? 'font-mono text-2xs' : ''}`}>
        {value || <span className="text-slate-300">—</span>}
      </div>
    </div>
  );
}

function ThresholdField({
  color,
  label,
  value,
}: {
  color: 'yellow' | 'red' | 'black';
  label: string;
  value?: number | null;
}) {
  const bg = {
    yellow: 'bg-amber-50 border-amber-200 text-amber-700',
    red: 'bg-rose-50 border-rose-200 text-rose-700',
    black: 'bg-slate-100 border-slate-300 text-slate-700',
  }[color];
  return (
    <div className={`rounded-md border px-2 py-1 ${bg}`}>
      <div className="text-2xs">{label}</div>
      <div className="text-sm font-semibold">{value ?? '—'}</div>
    </div>
  );
}

export default MetricDraftCard;
