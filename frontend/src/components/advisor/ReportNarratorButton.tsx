// 报告 AI 解读按钮（v2 架构 2026-07-25）
// 嵌入到 RunsPage 报告区，触发后弹出对话框
// 基于 run_id 生成业务解读 + 健康度评分 + 关键发现 + 建议
import { useState } from 'react';
import { Sparkles } from 'lucide-react';

import {
  AdvisorDialog,
  ReportNarrateCard,
  type AdvisorDialogProps,
} from './';

export interface ReportNarratorButtonProps {
  runId: string;
  projectVersionId?: string;
  period?: string;
  label?: string;
  className?: string;
}

const DIALOG_PROPS: Omit<AdvisorDialogProps, 'open' | 'onClose' | 'fixedExtra'> = {
  skillKey: 'report_narrator',
  title: 'AI 解读本期诊断报告',
  hint: 'AI 会基于本期诊断运行的指标、规则命中、跨域发现生成业务解读',
  placeholder: '可补充你的关注点，如：重点关注红牌区域、合规风险',
  apiEndpoint: 'reportNarrate',
  intent: 'report_narrate',
  renderDraft: (resp) => <ReportNarrateCard resp={resp} />,
};

export function ReportNarratorButton({
  runId,
  projectVersionId,
  period,
  label = 'AI 解读报告',
  className = '',
}: ReportNarratorButtonProps) {
  const [open, setOpen] = useState(false);
  const extra: Record<string, string> = { run_id: runId };
  if (projectVersionId) extra.project_version_id = projectVersionId;
  if (period) extra.period = period;

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-white bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 rounded-md transition shadow-sm ${className}`}
      >
        <Sparkles className="h-4 w-4" />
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

export default ReportNarratorButton;
