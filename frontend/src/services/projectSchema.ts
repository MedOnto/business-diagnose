// 项目Schema消费层 - 根据项目类型获取输出Schema驱动前端动态渲染
import { useCallback, useEffect, useState } from 'react';
import { api } from '@/services/api';
import { useAppStore } from '@/store/appStore';
import type { ProjectSchema } from '@/types';

// 默认招待费Schema（当后端不可用时降级使用）
const DEFAULT_ENTERTAINMENT_SCHEMA: ProjectSchema = {
  project_type: 'ENTERTAINMENT',
  fields: [
    { name: 'total_score', label: '综合得分', type: 'number', format: '0', group: '综合', description: '满分100' },
    { name: 'output_class', label: '输出分类', type: 'badge', format: null, group: '综合', description: 'RISK/CONCERN/NORMAL' },
    { name: 'color', label: '灯色', type: 'badge', format: null, group: '综合', description: 'RED/YELLOW/GREEN' },
    { name: 's1', label: '业绩得分', type: 'number', format: '0', group: '业绩维度', description: '满分55' },
    { name: 'perf_label', label: '业绩评价', type: 'text', format: null, group: '业绩维度', description: '' },
    { name: 'X1', label: '流向完成率', type: 'percent', format: '0.0%', group: '业绩维度', description: '' },
    { name: 's_fee_total', label: '费用得分', type: 'number', format: '0', group: '费用维度', description: '满分45' },
    { name: 'C1', label: '招待费率', type: 'percent', format: '0.00%', group: '费用维度', description: '' },
    { name: 'fee_amount', label: '月均招待费', type: 'number', format: '0,0.00', group: '费用维度', description: '元' },
    { name: 'income_ratio', label: '业绩比率', type: 'number', format: '0.00', group: '派生指标', description: 'X1/Y1' },
    { name: 'fee_ratio', label: '费率比率', type: 'number', format: '0.00', group: '派生指标', description: 'C1/A1' },
  ],
  color_rules: {
    RED: { label: '风险', icon: '🔴', badge: 'bg-red-50 text-red-700 border-red-200', description: '' },
    YELLOW: { label: '关注', icon: '⚠️', badge: 'bg-yellow-50 text-yellow-700 border-yellow-200', description: '' },
    GREEN: { label: '常规', icon: '✅', badge: 'bg-green-50 text-green-700 border-green-200', description: '' },
  },
  classification_rules: {
    RISK: { label: '风险', color: 'RED', response_level: 'P0', description: '' },
    CONCERN: { label: '关注', color: 'YELLOW', response_level: 'P1', description: '' },
    NORMAL: { label: '常规', color: 'GREEN', response_level: null, description: '' },
  },
};

// Schema缓存（避免重复请求）
const schemaCache = new Map<string, ProjectSchema>();

/**
 * 获取项目输出Schema的Hook
 * @param projectType 项目类型（如 "ENTERTAINMENT"），为空时从当前选中项目推导
 */
export function useProjectSchema(projectType?: string): {
  schema: ProjectSchema | null;
  loading: boolean;
  error: string | null;
} {
  const [schema, setSchema] = useState<ProjectSchema | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const selectedProjectId = useAppStore((s) => s.selectedProjectId);

  const fetchSchema = useCallback(async (type: string) => {
    // 检查缓存
    if (schemaCache.has(type)) {
      setSchema(schemaCache.get(type)!);
      setLoading(false);
      return;
    }

    try {
      setLoading(true);
      setError(null);
      const result = await api.plugins.schema(type);
      schemaCache.set(type, result);
      setSchema(result);
    } catch {
      // 降级到默认Schema
      if (type === 'ENTERTAINMENT') {
        setSchema(DEFAULT_ENTERTAINMENT_SCHEMA);
      } else {
        setError(`无法加载项目类型 ${type} 的Schema`);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const type = projectType || 'ENTERTAINMENT';
    void fetchSchema(type);
  }, [projectType, selectedProjectId, fetchSchema]);

  return { schema, loading, error };
}

/**
 * 根据项目ID获取项目类型
 */
export function useProjectType(projectId?: string | null): string {
  const selectedProjectId = useAppStore((s) => s.selectedProjectId);
  const [projectType, setProjectType] = useState('ENTERTAINMENT');

  useEffect(() => {
    const id = projectId ?? selectedProjectId;
    if (!id) {
      setProjectType('ENTERTAINMENT');
      return;
    }
    // 从项目列表缓存中查找（简化处理：默认ENTERTAINMENT）
    // 未来可扩展为从API获取
    setProjectType('ENTERTAINMENT');
  }, [projectId, selectedProjectId]);

  return projectType;
}

// 导出默认Schema供直接使用
export { DEFAULT_ENTERTAINMENT_SCHEMA };
