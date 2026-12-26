// 6. 诊断运行
import { get, post } from '../http';
import type { DiagnosticRun, DiagnosticSignal, PaginatedResponse } from '@/types';

interface RunSubmission {
  run_id: string;
  status: string;
}

export const runs = {
  list: (params?: Record<string, unknown>) =>
    get<PaginatedResponse<DiagnosticRun>>('/runs/diagnostic-runs', { params }),
  create: (payload: Pick<DiagnosticRun, 'project_version_id' | 'period' | 'scope_id'> & { idempotency_key: string }) =>
    post<RunSubmission>('/runs/diagnostic-runs', payload),
  get: (id: string) => get<DiagnosticRun>(`/runs/diagnostic-runs/${id}`),
  retry: (id: string) => post<RunSubmission>(`/runs/diagnostic-runs/${id}:retry`),
  signals: (subjectId: string, params?: Record<string, unknown>) =>
    get<PaginatedResponse<DiagnosticSignal>>(`/runs/subjects/${subjectId}/signals`, { params }),
};
