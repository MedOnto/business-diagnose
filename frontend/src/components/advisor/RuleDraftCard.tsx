// 规则 AI 助手 - 草稿展示卡
// 展示 rule_advisor Skill 返回的 YAML DSL 草稿（含规则列表、冲突检测）
import { AlertTriangle, Copy, CheckCircle2 } from 'lucide-react';
import { useState } from 'react';

import { showToast } from '@/components/Toast';
import type { AdvisorResponse, RuleAdvisorDraft } from '@/types';

const COLOR_BADGE: Record<string, string> = {
  GREEN: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  YELLOW: 'bg-amber-50 text-amber-700 border-amber-200',
  RED: 'bg-rose-50 text-rose-700 border-rose-200',
  BLACK: 'bg-slate-100 text-slate-700 border-slate-300',
};

export function RuleDraftCard({ resp }: { resp: AdvisorResponse }) {
  const draft = resp.draft as RuleAdvisorDraft;
  const yamlText = (resp.context?.yaml_text as string) ?? '';
  const conflicts = (resp.context?.conflicts as Array<Record<string, unknown>>) ?? [];
  const rules = draft.rules ?? [];
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    if (!yamlText) return;
    navigator.clipboard.writeText(yamlText).then(
      () => {
        setCopied(true);
        showToast('YAML 已复制到剪贴板', 'success');
        setTimeout(() => setCopied(false), 2000);
      },
      () => showToast('复制失败', 'error')
    );
  };

  return (
    <div className="space-y-3">
      {conflicts.length > 0 && (
        <div className="rounded-md bg-amber-50 border border-amber-200 px-3 py-2 text-sm">
          <div className="flex items-center gap-1.5 text-amber-700 font-semibold mb-1">
            <AlertTriangle className="h-3.5 w-3.5" />
            检测到 {conflicts.length} 个潜在冲突
          </div>
          <ul className="space-y-0.5 text-2xs text-amber-800">
            {conflicts.slice(0, 3).map((c, i) => (
              <li key={i}>
                · 与 [{String(c.existing_rule ?? '?')}] 阈值{' '}
                {Array.isArray(c.overlap_values)
                  ? c.overlap_values.join(', ')
                  : String(c.overlap_values ?? '')}{' '}
                重叠
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="rounded-md border border-slate-200 bg-white p-3">
        <div className="flex items-center justify-between mb-2">
          <div className="text-2xs font-semibold text-slate-500 uppercase tracking-wide">
            规则列表 ({rules.length})
          </div>
          {yamlText && (
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1 text-2xs text-blue-600 hover:text-blue-800"
            >
              {copied ? <CheckCircle2 className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
              {copied ? '已复制' : '复制 YAML'}
            </button>
          )}
        </div>
        {rules.length === 0 ? (
          <div className="text-sm text-slate-400">未生成规则</div>
        ) : (
          <ul className="space-y-2">
            {rules.map((r, i) => (
              <li key={i} className="border border-slate-100 rounded p-2 text-sm">
                <div className="flex items-center gap-2 mb-1">
                  <span className="font-medium text-slate-800">{r.rule_name}</span>
                  <span
                    className={`text-2xs px-1.5 py-0.5 rounded border ${
                      COLOR_BADGE[r.color] ?? 'bg-slate-50'
                    }`}
                  >
                    {r.color}
                  </span>
                  {r.priority && (
                    <span className="text-2xs text-slate-500">{r.priority}</span>
                  )}
                </div>
                <code className="block text-2xs px-2 py-1 bg-slate-50 rounded font-mono text-slate-700">
                  {r.condition}
                </code>
                {r.description && (
                  <p className="text-2xs text-slate-500 mt-1">{r.description}</p>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>

      {yamlText && (
        <details className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2">
          <summary className="text-2xs font-semibold text-slate-500 uppercase tracking-wide cursor-pointer">
            YAML DSL 原文
          </summary>
          <pre className="mt-2 text-2xs overflow-x-auto font-mono text-slate-700 whitespace-pre">
            {yamlText}
          </pre>
        </details>
      )}
    </div>
  );
}

export default RuleDraftCard;
