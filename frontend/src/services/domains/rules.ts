// 4. 规则
import { get, post, put, del } from '../http';
import type { RuleSet, RuleVersion } from '@/types';

export const rules = {
  list: (params?: Record<string, unknown>) => get<RuleSet[]>('/rules', { params }),
  get: (id: string) => get<RuleVersion[]>(`/rules/${id}/versions`),
  // B3：列出所有规则版本（治理中心视图）
  listVersions: (params?: {
    ruleset_id?: string;
    approval_status?: string;
    page?: number;
    page_size?: number;
  }) =>
    get<{
      items: RuleVersion[];
      total: number;
      page: number;
      page_size: number;
    }>('/rules/rule-versions', { params }),
  // B3：创建规则版本
  createVersion: (rulesetId: string, payload: {
    version: string;
    dsl: string;
    change_reason?: string;
  }) =>
    post<{ version_id: string; ruleset_id: string; version: string; status: string }>(
      `/rules/rulesets/${rulesetId}/versions`,
      payload
    ),
  // B3：更新规则版本（仅 DRAFT 状态）
  updateVersion: (versionId: string, payload: {
    version?: string;
    dsl?: string;
    change_reason?: string;
  }) => put<{ updated: boolean; version_id: string }>(`/rules/rule-versions/${versionId}`, payload),
  // B3：删除规则版本（仅 DRAFT 状态）
  deleteVersion: (versionId: string) =>
    del<{ deleted: boolean; version_id: string }>(`/rules/rule-versions/${versionId}`),
  // B3：发布规则版本
  publishVersion: (versionId: string) =>
    post<{ published: boolean; version_id: string; status: string }>(
      `/rules/rule-versions/${versionId}/publish`,
      {}
    ),
  // B3：下线规则版本
  retireVersion: (versionId: string) =>
    post<{ retired: boolean; version_id: string; status: string }>(
      `/rules/rule-versions/${versionId}/retire`,
      {}
    ),
  // 解析规则版本 YAML → 结构化（决策表 + 子规则 + 证据模板）
  getParsed: (versionId: string) =>
    get<{
      version_id: string;
      rule_id: string;
      version_label: string;
      layer: string;
      scope: { subjectType: string; domain: string; subDomain: string };
      quality_gate: { completenessGte?: number };
      inputs: string[];
      decision: Array<{
        when?: string;
        otherwise?: Record<string, unknown>;
        output: Record<string, unknown>;
      }>;
      evidence_template: string;
      effective_period: { from?: string; to?: string };
      sub_rules: Array<{ rule_id: string; version: string; description: string }>;
      raw_dsl: string;
      parse_error: string | null;
    }>(`/rules/rule-versions/${versionId}/parsed`),
};
