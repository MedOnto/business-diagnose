// 演示用：哪些 case 显示哪些处置标签
// 场景按架构 §4.2 Agent 分工 + §10.3 合规边界
// 真实业务接入时，应由后端 diagnostic_case.disposition_tags 字段提供
import type { DispositionTag } from '@/types';

export const MOCK_DISPOSITION: Record<string, DispositionTag[]> = {
  // 前 6 个 case 各演示一种典型标签（按列表顺序匹配第 1~6 条）
  'case-001': ['VETO_ABS'],   // 合规一票否决（黑灯）
  'case-002': ['P0'],         // 政策红线（黑/红）
  'case-003': ['P1'],         // 关键数据契约缺失（红）
  'case-004': ['FOCUS'],      // 一般关注（黄）
  'case-005': ['RISK'],       // 风险预警（红）
  'case-006': ['P0', 'FOCUS'], // 多标签叠加示例
};

/** 根据 case id 查 mock 处置标签（无则空数组） */
export function getMockDisposition(caseId: string): DispositionTag[] {
  return MOCK_DISPOSITION[caseId] ?? [];
}
