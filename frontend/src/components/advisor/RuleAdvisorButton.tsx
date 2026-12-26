// 规则 AI 助手按钮（v2 架构 2026-07-25）
// 嵌入到 RulesPage 顶部，触发后弹出对话框
// 用户描述规则条件 → AI 生成 YAML DSL 草稿 → 用户可一键应用到规则编辑器
import { useState } from 'react';
import { Bot } from 'lucide-react';

import {
  AdvisorDialog,
  RuleDraftCard,
  type AdvisorDialogProps,
} from './';

export interface RuleAdvisorButtonProps {
  projectVersionId?: string;
  /** 用户在对话框中确认后，把草稿回填到外部规则编辑器 */
  onApply?: (yamlText: string, explanation: string) => void;
  label?: string;
  className?: string;
}

const DIALOG_PROPS: Omit<AdvisorDialogProps, 'open' | 'onClose'> = {
  skillKey: 'rule_advisor',
  title: 'AI 帮你写规则',
  hint: '用自然语言描述判定逻辑，AI 会参考现有规则和指标生成 YAML DSL 草稿',
  placeholder: '例如：D2 招待费超过 12000 元标红，连续 3 月增长率 > 20% 标黄',
  apiEndpoint: 'rule',
  intent: 'rule_config',
  renderDraft: (resp) => <RuleDraftCard resp={resp} />,
};

export function RuleAdvisorButton({
  projectVersionId,
  onApply: _onApply,
  label = 'AI 写规则',
  className = '',
}: RuleAdvisorButtonProps) {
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

export default RuleAdvisorButton;
