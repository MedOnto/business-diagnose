// 16. 任务与待办（V2.0 新增）
import { get } from '../http';
import type { PaginatedResponse } from '@/types';

export const tasks = {
  // 我的待办（分页：返回 {items,total,page,size}）
  myTodos: (params?: { status_filter?: string; action?: string; project_id?: string; page?: number; size?: number }) =>
    get<PaginatedResponse<Record<string, unknown>>>('/tasks/tasks/my-todos', { params }),
  stats: () => get<Record<string, number>>('/tasks/tasks/stats'),
};
