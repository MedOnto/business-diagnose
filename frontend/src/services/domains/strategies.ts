// 18. 策略（P0-1 多项目支撑 2026-07-25）
import { get, post, patch, del } from '../http';

export const strategies = {
  list: (params?: { project_version_id?: string; status?: string }) =>
    get<Array<Record<string, unknown>>>('/strategies', { params }),
  get: (id: string) => get<Record<string, unknown>>(`/strategies/${id}`),
  create: (payload: {
    project_version_id: string;
    code: string;
    name: string;
    scope?: Record<string, unknown>;
    description?: string;
  }) => post<{ id: string }>('/strategies', payload),
  updateStatus: (id: string, payload: { status: string }) =>
    patch<{ ok: boolean; strategy_id: string }>(`/strategies/${id}`, payload),
  delete: (id: string) =>
    del<{ ok: boolean; deleted_id: string }>(`/strategies/${id}`),
  // 版本
  listVersions: (strategyId: string) =>
    get<Array<Record<string, unknown>>>(`/strategies/${strategyId}/versions`),
  createVersion: (strategyId: string, payload: {
    version: string;
    spec: Record<string, unknown>;
    change_note?: string;
    effective_from?: string;
  }) => post<{ id: string }>(`/strategies/${strategyId}/versions`, payload),
  publishVersion: (versionId: string) =>
    post<{ ok: boolean; version_id: string }>(`/strategies/versions/${versionId}/publish`),
  retireVersion: (versionId: string) =>
    post<{ ok: boolean; version_id: string }>(`/strategies/versions/${versionId}/retire`),
  // 动作
  listActions: (versionId: string) =>
    get<Array<Record<string, unknown>>>(`/strategies/versions/${versionId}/actions`),
  addAction: (versionId: string, payload: {
    action_type: string;
    target?: string;
    params?: Record<string, unknown>;
    sort_order?: number;
    enabled?: boolean;
  }) => post<{ id: string }>(`/strategies/versions/${versionId}/actions`, payload),
  deleteAction: (actionId: string) =>
    del<{ ok: boolean; deleted_id: string }>(`/strategies/actions/${actionId}`),
  // 规则-策略联动
  recommend: (payload: {
    project_version_id: string;
    rule_result: Record<string, unknown>;
    subject_id?: string;
  }) => post<Array<{
    strategy: Record<string, unknown>;
    version: Record<string, unknown>;
    actions: Array<Record<string, unknown>>;
    match_score: number;
  }>>('/strategies/recommend', payload),
};
