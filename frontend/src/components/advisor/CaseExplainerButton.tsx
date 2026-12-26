// 案例 AI 解释按钮（v2 架构 2026-07-25）
// 嵌入到 CaseDetailPage "报告" Tab，触发后弹出对话框
// 用户提问 → AI 解释该 case 为何被标红/黄/黑 → 给出根因 + 建议
import { useState } from 'react';
import { Bot } from 'lucide-react';

import {
  AdvisorDialog,
  CaseExplainCard,
  type AdvisorDialogProps,
} from './';

export interface CaseExplainerButtonProps {
  caseId: string;
  projectVersionId?: string;
  /** 可选：附加的问题（用户可继续追问） */
  defaultQuestion?: string;
  label?: string;
  className?: string;
}

const DIALOG_PROPS: Omit<AdvisorDialogProps, 'open' | 'onClose' | 'fixedExtra'> = {
  skillKey: 'case_explainer',
  title: 'AI 解读诊断信号',
  hint: 'AI 会基于该 case 的指标快照、规则命中、跨域发现解释为何被标红/黄/黑',
  placeholder: '可补充你的问题，如：这个 case 的根因是什么？应该怎么处理？',
  apiEndpoint: 'caseExplain',
  intent: 'case_explain',
  renderDraft: (resp) => <CaseExplainCard resp={resp} />,
};

export function CaseExplainerButton({
  caseId,
  projectVersionId,
  defaultQuestion: _defaultQuestion,
  label = 'AI 解释',
  className = '',
}: CaseExplainerButtonProps) {
  const [open, setOpen] = useState(false);
  void _defaultQuestion; // 保留 props 兼容性
  const extra: Record<string, string> = { case_id: caseId };
  if (projectVersionId) extra.project_version_id = projectVersionId;

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-blue-700 bg-blue-50 hover:bg-blue-100 border border-blue-200 rounded-md transition ${className}`}
      >
        <Bot className="h-4 w-4" />
        {label}
      </button>
      <AdvisorDialog
        {...DIALOG_PROPS}
        open={open}
        onClose={() => setOpen(false)}
        fixedExtra={extra}
      />
    </>
  );
}

export default CaseExplainerButton;
