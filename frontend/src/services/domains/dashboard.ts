// 10. Dashboard（双前缀 dashboard/dashboard）
import { get } from '../http';
import type {
  DashboardOverview,
  DashboardTrend,
  DashboardAccuracy,
  RiskPropagationReport,
} from '@/types';

export const dashboard = {
  overview: () => get<DashboardOverview>('/dashboard/dashboard/overview'),
  trends: () => get<DashboardTrend[]>('/dashboard/dashboard/trends'),
  // M4 双轨准确率
  accuracy: (params?: Record<string, unknown>) =>
    get<DashboardAccuracy>('/dashboard/dashboard/accuracy', { params }),
  projectStats: (id: string) =>
    get<Record<string, unknown>>(`/dashboard/dashboard/projects/${id}/stats`),
  // v3.2 风险传导链
  riskPropagation: (period?: string) =>
    get<RiskPropagationReport>('/dashboard/dashboard/risk-propagation', {
      params: period ? { period } : undefined,
    }),
};
