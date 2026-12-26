// 案例 AI 解释 - 卡片（v2 架构 2026-07-25）
// 展示 case_explainer Skill 返回的信号解读 + 根因 + 建议
import { AlertTriangle, CheckCircle2, Lightbulb, Search } from 'lucide-react';

import type { AdvisorResponse, CaseExplainerDraft } from '@/types';

export function CaseExplainCard({ resp }: { resp: AdvisorResponse }) {
  const draft = (resp.draft as CaseExplainerDraft) ?? {
    explanation: '',
    root_causes: [],
    suggestions: [],
  };
  const explanation = draft.explanation || resp.explanation || '';

  return (
    <div className="space-y-3">
      {/* 信号解读 */}
      {explanation && (
        <div className="rounded-md border border-slate-200 bg-white p-3">
          <div className="text-2xs font-semibold text-slate-500 uppercase tracking-wide mb-2 flex items-center gap-1">
            <Search className="h-3 w-3" />
            信号解读
          </div>
          <div className="text-sm text-slate-700 leading-relaxed whitespace-pre-wrap">
            {explanation}
          </div>
        </div>
      )}

      {/* 可能的根因 */}
      {draft.root_causes?.length > 0 && (
        <div className="rounded-md border border-slate-200 bg-white p-3">
          <div className="text-2xs font-semibold text-slate-500 uppercase tracking-wide mb-2 flex items-center gap-1">
            <Lightbulb className="h-3 w-3" />
            可能的根因 ({draft.root_causes.length})
          </div>
          <ol className="space-y-2">
            {draft.root_causes.map((c, i) => (
              <li key={i} className="flex items-start gap-2">
                <span className="shrink-0 w-5 h-5 rounded-full bg-amber-100 text-amber-700 text-2xs flex items-center justify-center font-semibold">
                  {i + 1}
                </span>
                <div className="flex-1 min-w-0">
                  <p className="text-sm text-slate-700">{c.statement}</p>
                  {typeof c.confidence === 'number' && (
                    <div className="text-2xs text-slate-500 mt-0.5">
                      置信度 {(c.confidence * 100).toFixed(0)}%
                    </div>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </div>
      )}

      {/* 建议 */}
      {draft.suggestions?.length > 0 && (
        <div className="rounded-md border border-slate-200 bg-white p-3">
          <div className="text-2xs font-semibold text-slate-500 uppercase tracking-wide mb-2 flex items-center gap-1">
            <CheckCircle2 className="h-3 w-3" />
            处理建议 ({draft.suggestions.length})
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

export default CaseExplainCard;
