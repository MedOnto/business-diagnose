// 14. 工作协同门户（架构师 ADR-01 统一入口）
// 5 段流水线状态、我的待办、最近活动、最近项目
import { get } from '../http';
import type { PipelineStageStatus, TodoItem, ActivityItem, RecentProject, PaginatedResponse } from '@/types';

export const workspace = {
  pipelineStatus: () =>
    get<{ stages: PipelineStageStatus[] }>('/reports/reports/workspace/pipeline-status'),
  myTodos: (params?: { page?: number; size?: number }) =>
    get<PaginatedResponse<TodoItem>>('/reports/reports/workspace/my-todos', { params }),
  recentActivity: () =>
    get<{ items: ActivityItem[] }>('/reports/reports/workspace/recent-activity'),
  recentProjects: () =>
    get<{ items: RecentProject[] }>('/reports/reports/workspace/recent-projects'),
};
