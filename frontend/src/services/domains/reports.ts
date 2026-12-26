// 13. 试点就绪报告（治理中心 · v2.0 试点验收，路径双前缀 reports/reports）
// 仅保留后端仍提供的 M9（全面应用评估）与 M10（跨企业 / 跨 BU 复用）报告端点。
// 其余试点/Q3/覆盖率/PDCA/准确率/知识/三模块入口等报告端点已下线（见后端删除迁移 0003）。
import { get } from '../http';
import type {
  M9RuleEvaluation,
  M9CrossDomainRootcause,
  M9ProjectTemplateCenter,
  M9RolloutGovernance,
  M10BusinessAbstraction,
  M10TenantIsolation,
  M10IndustryTemplateReport,
  M10Readiness,
} from '@/types';

export const reports = {
  // 全面应用评估（治理中心 · 推广）
  m9RuleEvaluation: () =>
    get<M9RuleEvaluation>('/reports/reports/rule-evaluation'),
  m9CrossDomainRootcause: () =>
    get<M9CrossDomainRootcause>('/reports/reports/cross-domain-rootcause'),
  m9ProjectTemplateCenter: () =>
    get<M9ProjectTemplateCenter>('/reports/reports/project-template-center'),
  m9RolloutGovernance: () =>
    get<M9RolloutGovernance>('/reports/reports/m9-rollout-governance'),
  // 跨企业 / 跨 BU 复用（治理中心 · 跨企业）
  m10BusinessAbstraction: () =>
    get<M10BusinessAbstraction>('/reports/reports/business-abstraction'),
  m10TenantIsolation: () =>
    get<M10TenantIsolation>('/reports/reports/tenant-isolation'),
  m10IndustryTemplate: () =>
    get<M10IndustryTemplateReport>('/reports/reports/industry-template'),
  m10Readiness: () =>
    get<M10Readiness>('/reports/reports/m10-readiness'),
};
