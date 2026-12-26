// 2. 项目
import { get, post } from '../http';
import type { Project, ProjectVersion, PipelineStageStatus } from '@/types';

export const projects = {
  list: (params?: Record<string, unknown>) => get<Project[]>('/projects', { params }),
  get: (id: string) => get<Project>(`/projects/${id}`),
  create: (payload: Partial<Project>) => post<Project>('/projects', payload),
  createVersion: (id: string, payload: Partial<ProjectVersion>) =>
    post<ProjectVersion>(`/projects/${id}/versions`, payload),
  validateVersion: (id: string) =>
    post<{ valid: boolean; issues?: string[] }>(`/projects/${id}/versions:validate`),
  submitVersion: (id: string) =>
    post<ProjectVersion>(`/projects/${id}/versions:submit`),
  // K-1 项目级 5 段流水线状态（架构师 §1.3）
  pipelineStatus: (id: string) =>
    get<{
      project_id: string;
      project_code: string;
      project_name: string;
      period: string;
      stages: PipelineStageStatus[];
    }>(`/projects/${id}/pipeline-status`),
};
