// 3. 指标
import { get } from '../http';
import type { MetricDefinition, MetricSnapshot, PaginatedResponse } from '@/types';

export const metrics = {
  list: (params?: Record<string, unknown>) =>
    get<PaginatedResponse<MetricDefinition>>('/metrics', { params }),
  get: (id: string) => get<MetricDefinition>(`/metrics/${id}`),
  // 后端 lineage 接口返回 { metric_id, expression, snapshots: [...] }，
  // 这里提取 snapshots 数组返回，便于调用方直接 .map
  lineage: async (id: string): Promise<MetricSnapshot[]> => {
    const res = await get<{ snapshots?: MetricSnapshot[] }>(
      `/metrics/${id}/lineage`
    );
    return res.snapshots ?? [];
  },
};
