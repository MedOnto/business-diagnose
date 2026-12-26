// 17. AI 顾问 Skill（v2 架构 2026-07-25）
// 5 个 LLM 驱动的 Skill：metric_advisor / rule_advisor / strategy_advisor /
// report_narrator / case_explainer。诊断规则类（d2_fee_*）不进 Agent 编排，
// 保留为项目级固定规则，诊断时直接调用 rule_engine。
import { post, get } from '../http';
import type { AdvisorRequest, AdvisorResponse, AdvisorSkillInfo } from '@/types';

export const advisor = {
  // 指标 AI 助手：自然语言 → 指标定义草稿
  metric: (payload: AdvisorRequest) =>
    post<AdvisorResponse>('/advisor/metric', payload),
  // 规则 AI 助手：自然语言 → YAML DSL 草稿
  rule: (payload: AdvisorRequest) =>
    post<AdvisorResponse>('/advisor/rule', payload),
  // 策略 AI 助手：自然语言 → 策略 + 动作序列草稿
  strategy: (payload: AdvisorRequest) =>
    post<AdvisorResponse>('/advisor/strategy', payload),
  // 报告 AI 解读：run_id → 业务解读文本
  reportNarrate: (payload: AdvisorRequest) =>
    post<AdvisorResponse>('/advisor/report-narrate', payload),
  // 案例 AI 解释：case_id → 解释 + 根因 + 建议
  caseExplain: (payload: AdvisorRequest) =>
    post<AdvisorResponse>('/advisor/case-explain', payload),
  // 列出所有可用 AI 顾问 Skill
  listSkills: () =>
    get<{ skills: Record<string, AdvisorSkillInfo>; count: number }>(
      '/advisor/skills'
    ),
};
