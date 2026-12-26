// 5. 数据接入（双前缀 ingestion/ingestion-batches）
import { get, post } from '../http';
import type { IngestionBatch, PaginatedResponse } from '@/types';

export const ingestion = {
  list: (params?: Record<string, unknown>) =>
    get<PaginatedResponse<IngestionBatch>>('/ingestion/ingestion-batches', { params }),
  create: (payload: Partial<IngestionBatch>) =>
    post<IngestionBatch>('/ingestion/ingestion-batches', payload),
  validate: (id: string) =>
    post<{ score: number; decision: string }>(`/ingestion/ingestion-batches/${id}:validate`),
  // A.4 数据质量 3 Tab 总览
  qualityOverview: (params?: { period?: string }) =>
    get<{
      period: string;
      summary: {
        total_batches: number;
        validated: number;
        blocked: number;
        pass: number;
        warn: number;
        fail: number;
        avg_score: number;
      };
      batches: Array<{
        id: string;
        contract_id: string;
        period: string;
        row_count: number;
        batch_status: string;
        ingested_at: string;
        source?: string;
        contract_sla?: string;
        score?: number;
        decision?: string;
        checked_at?: string;
      }>;
      issues: Array<{
        id: string;
        contract_id: string;
        period: string;
        row_count: number;
        batch_status: string;
        ingested_at: string;
        source?: string;
        contract_sla?: string;
        score?: number;
        decision?: string;
        checked_at?: string;
      }>;
      replenishments: Array<{
        id: string;
        contract_id: string;
        period: string;
        row_count: number;
        batch_status: string;
        ingested_at: string;
        source?: string;
        contract_sla?: string;
        score?: number;
        decision?: string;
        checked_at?: string;
      }>;
    }>('/ingestion/data-quality/overview', { params }),
};
