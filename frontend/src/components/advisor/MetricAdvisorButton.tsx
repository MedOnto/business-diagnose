// 指标 AI 助手按钮（v2 架构 2026-07-25）
// 嵌入到 MetricsPage 顶部，触发后弹出对话框
// 用户描述需求 → AI 生成指标草稿 → 用户可一键应用回指标表单
import { useState } from 'react';
import { Bot } from 'lucide-react';

import {
  AdvisorDialog,
  MetricDraftCard,
  type AdvisorDialogProps,
} from './';

export interface MetricAdvisorButtonProps {
  projectVersionId?: string;
  /** 用户在对话框中确认后，把草稿回填到外部表单（暂未在 v2.0 接入，保留供未来扩展） */
  onApply?: (draft: Record<string, unknown>, explanation: string) => void;
  /** 自定义按钮文案 / 样式 */
  label?: string;
  className?: string;
}

const DIALOG_PROPS: Omit<AdvisorDialogProps, 'open' | 'onClose'> = {
  skillKey: 'metric_advisor',
  title: 'AI 帮你配指标',
  hint: '用自然语言描述你想要的指标，AI 会参考现有指标体系生成草稿',
  placeholder: '例如：监控华南区代表的招待费月异常，超过 12000 元标红',
  apiEndpoint: 'metric',
  intent: 'metric_config',
  renderDraft: (resp) => <MetricDraftCard resp={resp} />,
};

export function MetricAdvisorButton({
  projectVersionId,
  onApply: _onApply,
  label = 'AI 配指标',
  className = '',
}: MetricAdvisorButtonProps) {
  const [open, setOpen] = useState(false);
  void _onApply; // 保留 props 兼容性，未来在 AdvisorDialog 中接入"应用到表单"按钮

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
        fixedExtra={
          projectVersionId
            ? { project_version_id: projectVersionId }
            : undefined
        }
      />
    </>
  );
}

export default MetricAdvisorButton;
