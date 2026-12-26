// 18. 审批流模板（P0-3 多项目支撑 2026-07-25）
import { get, post, patch, del } from '../http';

export const workflowTemplates = {
  list: (params?: { project_id?: string; flow_type?: string; include_global?: boolean }) =>
    get<Array<Record<string, unknown>>>('/workflow-templates', { params }),
  get: (id: string) =>
    get<Record<string, unknown> & { stages: Array<Record<string, unknown>> }>(
      `/workflow-templates/${id}`
    ),
  create: (payload: {
    code: string;
    name: string;
    flow_type: string;
    project_id?: string;
    subject_role?: string;
    approver_role?: string;
    cc_roles?: string[];
    sla_hours?: number;
    is_default?: boolean;
    description?: string;
  }) => post<{ id: string }>('/workflow-templates', payload),
  update: (id: string, payload: {
    name?: string;
    sla_hours?: number;
    is_default?: boolean;
    description?: string;
    cc_roles?: string[];
  }) => patch<{ ok: boolean; template_id: string }>(`/workflow-templates/${id}`, payload),
  delete: (id: string) =>
    del<{ ok: boolean; deleted_id: string }>(`/workflow-templates/${id}`),
  // 阶段
  listStages: (templateId: string) =>
    get<Array<Record<string, unknown>>>(`/workflow-templates/${templateId}/stages`),
  addStage: (templateId: string, payload: {
    stage_order: number;
    stage_name: string;
    approver_role: string;
    approver_position_type?: string;
    sla_hours?: number;
    allow_auto_approve?: boolean;
    condition_expr?: string;
  }) => post<{ id: string }>(`/workflow-templates/${templateId}/stages`, payload),
  updateStage: (stageId: string, payload: {
    stage_name?: string;
    approver_role?: string;
    approver_position_type?: string;
    sla_hours?: number;
    allow_auto_approve?: boolean;
    condition_expr?: string;
  }) => patch<{ ok: boolean; stage_id: string }>(`/workflow-templates/stages/${stageId}`, payload),
  deleteStage: (stageId: string) =>
    del<{ ok: boolean; deleted_id: string }>(`/workflow-templates/stages/${stageId}`),
  // 解析
  resolve: (caseId: string) =>
    post<{
      template_id: string;
      template_code: string;
      flow_type: string;
      project_id: string | null;
      is_project_specific: boolean;
      source: string;
      description: string;
      stages: Array<Record<string, unknown>>;
    }>('/workflow-templates/resolve', { case_id: caseId }),
  resolveWithApprovers: (caseId: string) =>
    post<{
      flow: Record<string, unknown>;
      approvers: Array<Record<string, unknown>>;
    }>('/workflow-templates/resolve-with-approvers', { case_id: caseId }),
};
