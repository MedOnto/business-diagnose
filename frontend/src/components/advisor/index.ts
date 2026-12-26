// AI 顾问组件统一导出
// 5 个 AI 顾问 Skill 对应的对话框 + 草稿卡 + 集成按钮
export { AdvisorDialog, type AdvisorDialogProps } from './AdvisorDialog';
export { MetricDraftCard } from './MetricDraftCard';
export { RuleDraftCard } from './RuleDraftCard';
export { StrategyDraftCard } from './StrategyDraftCard';
export { ReportNarrateCard } from './ReportNarrateCard';
export { CaseExplainCard } from './CaseExplainCard';

// 集成按钮（嵌入到业务页面）
export { MetricAdvisorButton, type MetricAdvisorButtonProps } from './MetricAdvisorButton';
export { RuleAdvisorButton, type RuleAdvisorButtonProps } from './RuleAdvisorButton';
export { StrategyAdvisorButton, type StrategyAdvisorButtonProps } from './StrategyAdvisorButton';
export { CaseExplainerButton, type CaseExplainerButtonProps } from './CaseExplainerButton';
export { ReportNarratorButton, type ReportNarratorButtonProps } from './ReportNarratorButton';
