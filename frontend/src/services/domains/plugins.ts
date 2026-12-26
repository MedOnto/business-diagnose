// 插件管理 API（多诊断项目支持）
import { get } from '../http';
import type { ProjectSchema } from '@/types';

export const plugins = {
  list: () => get<Array<Record<string, unknown>>>('/plugins/plugins'),
  detail: (projectType: string) => get<Record<string, unknown>>(`/plugins/plugins/${projectType}`),
  schema: (projectType: string) => get<ProjectSchema>(`/plugins/plugins/${projectType}/schema`),
};
