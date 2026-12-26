// 11. 审计（双前缀 audit/audit）
import { get } from '../http';
import type {
  AuditEvent,
  TraceByEntityResponse,
} from '@/types';

export const audit = {
  events: (params?: Record<string, unknown>) =>
    get<AuditEvent[]>('/audit/audit/events', { params }),
  event: (id: string) => get<AuditEvent>(`/audit/audit/events/${id}`),
  trace: (traceId: string) => get<AuditEvent[]>(`/audit/audit/trace/${traceId}`),
  traceByEntity: (params: { target_type: string; target_id: string; limit?: number }) =>
    get<TraceByEntityResponse>('/audit/audit/trace-by-entity', { params }),
  stats: () => get<Record<string, number>>('/audit/audit/stats'),
};
