// 7. 诊断卡（双前缀 cases/cases）
import { get, post } from '../http';
import type {
  DiagnosticCase,
  Color,
  DiagnosticSignal,
  WorkflowInstance,
  Appeal,
  ImprovementPlan,
  ManualLabelRequest,
  Evidence,
  CaseComparison,
  CaseReportSections,
  CrossDomainFindingListResponse,
  PaginatedResponse,
} from '@/types';

export const cases = {
  list: (params?: Record<string, unknown>) =>
    get<PaginatedResponse<DiagnosticCase> & { color_counts: Record<Color, number> }>('/cases/cases', { params }),
  get: (id: string) => get<DiagnosticCase & { signals?: DiagnosticSignal[]; workflow?: WorkflowInstance }>(`/cases/cases/${id}`),
  evidence: (id: string) => get<Evidence>(`/cases/cases/${id}/evidence`),
  publish: (id: string) => post<DiagnosticCase>(`/cases/cases/${id}:publish`),
  createAppeal: (id: string, payload: Partial<Appeal>) =>
    post<Appeal>(`/cases/cases/${id}/appeals`, payload),
  createPlan: (id: string, payload: Partial<ImprovementPlan>) =>
    post<ImprovementPlan>(`/cases/cases/${id}/improvement-plans`, payload),
  review: (id: string, payload: Record<string, unknown>) =>
    post<DiagnosticCase>(`/cases/cases/${id}:review`, payload),
  // M4 双轨人工对照
  manualLabel: (id: string, payload: ManualLabelRequest) =>
    post<{ case_id: string; manual_color: string; manual_decided_by: string }>(
      `/cases/cases/${id}:manual-label`,
      payload
    ),
  comparison: (id: string) =>
    get<CaseComparison>(`/cases/cases/${id}/comparison`),
  // v3.2 八段报告
  reportSections: (id: string) =>
    get<CaseReportSections>(`/cases/cases/${id}/report-sections`),
  // v3.2 跨域发现列表（因果分析页）
  crossDomainFindings: (params?: { subject_id?: string; period?: string; finding_type?: string; limit?: number }) =>
    get<CrossDomainFindingListResponse>('/cases/cases/cross-domain-findings', { params }),
  // V2.0 我的诊断卡（分页：返回 {items,total,page,size}）
  myCards: (params?: { q?: string; color?: string; project_id?: string; page?: number; size?: number }) =>
    get<PaginatedResponse<DiagnosticCase>>('/cases/cases/my-cards', { params }),
  // A.1 申诉管理 4 Tab
  appeals: {
    list: (params: { tab: 'pending' | 'mine' | 'decided' | 'all'; page?: number; size?: number }) =>
      get<{
        items: Array<{
          id: string;
          case_id: string;
          appellant: string;
          reason: string;
          status: string;
          decision: string | null;
          decided_by: string | null;
          decided_at: string | null;
          comment: string | null;
          created_at: string;
          subject_id?: string;
          case_color?: string;
          case_status?: string;
          period?: string;
        }>;
        total: number;
        page: number;
        size: number;
        tab: string;
      }>('/cases/appeals/list', { params }),
    detail: (id: string) =>
      get<{
        id: string;
        case_id: string;
        appellant: string;
        reason: string;
        evidence: unknown;
        status: string;
        decision: string | null;
        decided_by: string | null;
        decided_at: string | null;
        comment: string | null;
        case_color?: string;
        case_status?: string;
        period?: string;
        signals: import('@/types').DiagnosticSignal[];
        case: import('@/types').DiagnosticCase;
      }>(`/cases/appeals/list/${id}`),
  },
  // A.2 改进计划 3 Tab
  plans: {
    list: (params: { tab: 'mine' | 'pending' | 'all'; page?: number; size?: number }) =>
      get<{
        items: Array<{
          id: string;
          case_id: string;
          owner: string;
          smart_items: Array<{ key: string; value: string }> | string;
          due_at: string;
          approval_status: string;
          approved_by: string | null;
          approved_at: string | null;
          status: string;
          created_at: string;
          updated_at: string;
          subject_id?: string;
          case_status?: string;
          period?: string;
        }>;
        total: number;
        page: number;
        size: number;
        tab: string;
      }>('/cases/plans/list', { params }),
    detail: (id: string) =>
      get<{
        id: string;
        case_id: string;
        owner: string;
        smart_items: Array<{ key: string; value: string }> | string;
        due_at: string;
        approval_status: string;
        approved_by: string | null;
        approved_at: string | null;
        status: string;
        created_at: string;
        subject_id?: string;
        case_status?: string;
        period?: string;
        actions: Array<{
          id: string;
          plan_id: string;
          target_metric: string | null;
          baseline: number | null;
          target: number | null;
          actual: number | null;
          checkpoint_at: string | null;
          note: string | null;
        }>;
        case: import('@/types').DiagnosticCase;
      }>(`/cases/plans/list/${id}`),
  },
};
