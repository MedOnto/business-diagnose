// 策略 AI 助手按钮（v2 架构 2026-07-25）
// 嵌入到 StrategiesPage 顶部，触发后弹出对话框
// 用户描述响应策略 → AI 生成策略 + 动作序列草稿
import { useState } from 'react';
import { Bot } from 'lucide-react';

import {
  AdvisorDialog,
  StrategyDraftCard,
  type AdvisorDialogProps,
} from './';

export interface StrategyAdvisorButtonProps {
  projectVersionId?: string;
  /** 用户在对话框中确认后，把草稿回填到策略编辑器 */
  onApply?: (draft: Record<string, unknown>, explanation: string) => void;
  label?: string;
  className?: string;
}

const DIALOG_PROPS: Omit<AdvisorDialogProps, 'open' | 'onClose'> = {
  skillKey: 'strategy_advisor',
  title: 'AI 帮你配策略',
  hint: '用自然语言描述响应策略，AI 会参考现有策略和审批流模板生成草稿',
  placeholder: '例如：标红后 3 天内自动抄送地区经理，黑牌立即冻结订单',
  apiEndpoint: 'strategy',
  intent: 'strategy_config',
  renderDraft: (resp) => <StrategyDraftCard resp={resp} />,
};

export function StrategyAdvisorButton({
  projectVersionId,
  onApply: _onApply,
  label = 'AI 配策略',
  className = '',
}: StrategyAdvisorButtonProps) {
  const [open, setOpen] = useState(false);
  void _onApply; // 保留 props 兼容性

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

export default StrategyAdvisorButton;
