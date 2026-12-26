// 15. 治理中心状态条（仅 governance 角色可见）
import { get } from '../http';
import type { GovernanceStatusBarReport, DomainDashboardReport } from '@/types';

export const governance = {
  statusBar: () =>
    get<GovernanceStatusBarReport>('/reports/reports/governance/status-bar'),
  // v7.3 12 域治理仪表盘
  domainsDashboard: () =>
    get<DomainDashboardReport>('/domains/domains/dashboard'),
};
