// 8. 工作流（双前缀 workflows/workflows）
import { get, post, patch } from '../http';
import type { WorkflowInstance, Appeal, ImprovementPlan } from '@/types';

export const workflows = {
  get: (id: string) => get<WorkflowInstance>(`/workflows/workflows/${id}`),
  escalate: (id: string, payload: Record<string, unknown>) =>
    post<WorkflowInstance>(`/workflows/workflows/${id}:escalate`, payload),
  decideAppeal: (id: string, payload: Record<string, unknown>) =>
    post<Appeal>(`/workflows/appeals/${id}:decide`, payload),
  approvePlan: (id: string, payload?: Record<string, unknown>) =>
    post<ImprovementPlan>(`/workflows/plans/${id}:approve`, payload),
  rejectPlan: (id: string, payload?: Record<string, unknown>) =>
    post<ImprovementPlan>(`/workflows/plans/${id}:reject`, payload),
  checkpoint: (id: string, payload: Record<string, unknown>) =>
    post<WorkflowInstance>(`/workflows/workflows/${id}:checkpoint`, payload),
  // V2.0 归档
  archive: (id: string) =>
    post<WorkflowInstance>(`/workflows/workflows/${id}:archive`),
  // P2 §4.7 阶段验收（PDCA 闭环）
  stageCheckpoint: (id: string, payload: {
    checkpoint_at?: string;
    attainment_rate?: number;
    signal_cleared?: boolean;
    note?: string;
  }) => patch<{
    plan_id: string;
    checkpoint_at: string;
    attainment_rate: number | null;
    signal_cleared: boolean | null;
    updated: boolean;
  }>(`/workflows/plans/${id}/stage-checkpoint`, payload),
};
