// 报告 AI 解读 - 卡片（v2 架构 2026-07-25）
// 展示 report_narrator Skill 返回的业务解读 + 健康度评分 + 关键发现 + 建议
import { Activity, AlertTriangle, CheckCircle2, Sparkles } from 'lucide-react';

import type { AdvisorResponse, ReportNarratorDraft } from '@/types';

const HEALTH_COLOR: Record<string, string> = {
  健康: 'text-emerald-600 bg-emerald-50 border-emerald-200',
  关注: 'text-amber-600 bg-amber-50 border-amber-200',
  异常: 'text-rose-600 bg-rose-50 border-rose-200',
  严重: 'text-slate-800 bg-slate-100 border-slate-300',
};

export function ReportNarrateCard({ resp }: { resp: AdvisorResponse }) {
  const draft = (resp.draft as ReportNarratorDraft) ?? {
    narrative: '',
    health_score: 0,
    health_level: '',
    top_findings: [],
    suggestions: [],
  };
  const narrative = draft.narrative || resp.explanation || '';
  const level = draft.health_level || '健康';
  const score = draft.health_score ?? 0;
  const colorCls = HEALTH_COLOR[level] ?? HEALTH_COLOR.健康;

  return (
    <div className="space-y-3">
      {/* 健康度评分 */}
      <div className={`rounded-md border px-3 py-3 ${colorCls}`}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4" />
            <span className="text-sm font-semibold">整体健康度</span>
          </div>
          <div className="text-right">
            <div className="text-2xl font-bold">{score}</div>
            <div className="text-2xs">{level}</div>
          </div>
        </div>
      </div>

      {/* 业务解读（叙述文本） */}
      {narrative && (
        <div className="rounded-md border border-slate-200 bg-white p-3">
          <div className="text-2xs font-semibold text-slate-500 uppercase tracking-wide mb-2">
            业务解读
          </div>
          <div className="text-sm text-slate-700 leading-relaxed whitespace-pre-wrap">
            {narrative}
          </div>
        </div>
      )}

      {/* 关键发现 */}
      {draft.top_findings?.length > 0 && (
        <div className="rounded-md border border-slate-200 bg-white p-3">
          <div className="text-2xs font-semibold text-slate-500 uppercase tracking-wide mb-2 flex items-center gap-1">
            <Activity className="h-3 w-3" />
            关键发现 ({draft.top_findings.length})
          </div>
          <ul className="space-y-1 text-sm text-slate-700">
            {draft.top_findings.map((f, i) => (
              <li key={i} className="flex items-start gap-1.5">
                <span className="text-blue-500 shrink-0">·</span>
                <span>{String(f.summary ?? f.title ?? JSON.stringify(f))}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* 建议 */}
      {draft.suggestions?.length > 0 && (
        <div className="rounded-md border border-slate-200 bg-white p-3">
          <div className="text-2xs font-semibold text-slate-500 uppercase tracking-wide mb-2 flex items-center gap-1">
            <CheckCircle2 className="h-3 w-3" />
            建议 ({draft.suggestions.length})
          </div>
          <ul className="space-y-1.5 text-sm">
            {draft.suggestions.map((s, i) => (
              <li key={i} className="flex items-start gap-2">
                {s.priority === 'P0' || s.priority === 'P1' ? (
                  <AlertTriangle className="h-3.5 w-3.5 text-rose-500 shrink-0 mt-0.5" />
                ) : (
                  <CheckCircle2 className="h-3.5 w-3.5 text-slate-400 shrink-0 mt-0.5" />
                )}
                <div className="min-w-0">
                  {s.priority && (
                    <span className="text-2xs px-1 py-0.5 bg-slate-100 rounded text-slate-600 mr-1">
                      {s.priority}
                    </span>
                  )}
                  <span className="text-slate-700">{s.action}</span>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export default ReportNarrateCard;
