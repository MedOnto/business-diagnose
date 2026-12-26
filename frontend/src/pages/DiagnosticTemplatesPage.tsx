// 诊断卡模板管理 - 管理各诊断项目的输出Schema（字段/灯色/分类规则）
import { useCallback, useEffect, useState } from 'react';
import {
  FileText,
  Layers,
  Palette,
  Tag,
  ChevronRight,
  Loader2,
} from 'lucide-react';
import { api } from '@/services/api';
import type { ProjectSchema, FieldDefinition } from '@/types';

// 插件元信息
interface PluginInfo {
  project_type: string;
  name: string;
  version: string;
  description?: string;
}

// 灯色预览样式
const COLOR_PREVIEW: Record<string, string> = {
  RED: 'bg-red-500',
  YELLOW: 'bg-yellow-500',
  GREEN: 'bg-emerald-500',
  BLACK: 'bg-slate-800',
};

export default function DiagnosticTemplatesPage() {
  const [plugins, setPlugins] = useState<PluginInfo[]>([]);
  const [selectedType, setSelectedType] = useState<string | null>(null);
  const [schema, setSchema] = useState<ProjectSchema | null>(null);
  const [loading, setLoading] = useState(true);
  const [schemaLoading, setSchemaLoading] = useState(false);

  // 加载插件列表
  const fetchPlugins = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api.plugins.list();
      const items = (list as unknown as PluginInfo[]) || [];
      setPlugins(items);
      // 默认选中第一个
      if (items.length > 0 && !selectedType) {
        setSelectedType(items[0].project_type);
      }
    } catch {
      // 静默
    } finally {
      setLoading(false);
    }
  }, [selectedType]);

  // 加载选中项目的Schema
  const fetchSchema = useCallback(async (type: string) => {
    setSchemaLoading(true);
    setSchema(null);
    try {
      const result = await api.plugins.schema(type);
      setSchema(result);
    } catch {
      // 静默
    } finally {
      setSchemaLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchPlugins();
  }, [fetchPlugins]);

  useEffect(() => {
    if (selectedType) {
      void fetchSchema(selectedType);
    }
  }, [selectedType, fetchSchema]);

  // 按 group 分组字段
  const fieldsByGroup = schema?.fields.reduce<Record<string, FieldDefinition[]>>((acc, f) => {
    const group = f.group || '其他';
    if (!acc[group]) acc[group] = [];
    acc[group].push(f);
    return acc;
  }, {}) ?? {};

  return (
    <div>
      {/* 页头 */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
          <FileText className="h-6 w-6 text-blue-600" />
          诊断卡模板
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          管理各诊断项目的输出字段、灯色规则和分类规则
        </p>
      </div>

      <div className="flex gap-6">
        {/* 左侧：模板列表 */}
        <div className="w-64 shrink-0">
          <div className="bg-white rounded-lg border border-slate-200 overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-100 bg-slate-50">
              <span className="text-sm font-medium text-slate-700">项目类型</span>
            </div>
            {loading ? (
              <div className="p-4 flex items-center gap-2 text-slate-400">
                <Loader2 className="h-4 w-4 animate-spin" />
                <span className="text-sm">加载中...</span>
              </div>
            ) : plugins.length === 0 ? (
              <div className="p-4 text-sm text-slate-400">暂无模板</div>
            ) : (
              <div className="divide-y divide-slate-50">
                {plugins.map((p) => (
                  <button
                    key={p.project_type}
                    onClick={() => setSelectedType(p.project_type)}
                    className={`w-full text-left px-4 py-3 flex items-center gap-3 transition-colors ${
                      selectedType === p.project_type
                        ? 'bg-blue-50 border-l-2 border-blue-500'
                        : 'hover:bg-slate-50 border-l-2 border-transparent'
                    }`}
                  >
                    <div className="flex-1 min-w-0">
                      <div className="text-sm font-medium text-slate-800 truncate">
                        {p.name || p.project_type}
                      </div>
                      <div className="text-xs text-slate-400 mt-0.5">
                        {p.project_type} · v{p.version}
                      </div>
                    </div>
                    <ChevronRight className="h-4 w-4 text-slate-300" />
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* 右侧：模板详情 */}
        <div className="flex-1 min-w-0">
          {!selectedType ? (
            <div className="bg-white rounded-lg border border-slate-200 p-12 text-center text-slate-400">
              <FileText className="h-12 w-12 mx-auto mb-3 opacity-30" />
              <p>请选择一个诊断项目模板</p>
            </div>
          ) : schemaLoading ? (
            <div className="bg-white rounded-lg border border-slate-200 p-12 text-center text-slate-400">
              <Loader2 className="h-8 w-8 mx-auto mb-3 animate-spin" />
              <p>加载模板详情...</p>
            </div>
          ) : !schema ? (
            <div className="bg-white rounded-lg border border-slate-200 p-12 text-center text-slate-400">
              <p>无法加载模板详情</p>
            </div>
          ) : (
            <div className="space-y-6">
              {/* 输出字段 */}
              <section className="bg-white rounded-lg border border-slate-200">
                <div className="px-5 py-4 border-b border-slate-100 flex items-center gap-2">
                  <Layers className="h-4 w-4 text-slate-500" />
                  <h2 className="text-sm font-medium text-slate-700">输出字段</h2>
                  <span className="text-xs text-slate-400 ml-auto">{schema.fields.length} 个字段</span>
                </div>
                <div className="p-5 space-y-4">
                  {Object.entries(fieldsByGroup).map(([group, fields]) => (
                    <div key={group}>
                      <div className="text-xs font-medium text-slate-500 mb-2 flex items-center gap-1.5">
                        <Tag className="h-3 w-3" />
                        {group}
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2">
                        {fields.map((f) => (
                          <div
                            key={f.name}
                            className="bg-slate-50 border border-slate-100 rounded-md px-3 py-2"
                          >
                            <div className="flex items-center justify-between">
                              <span className="text-sm font-medium text-slate-700">{f.label}</span>
                              <span className="text-2xs px-1.5 py-0.5 bg-white border border-slate-200 rounded text-slate-500">
                                {f.type}
                              </span>
                            </div>
                            <div className="text-xs text-slate-400 mt-1 font-mono">{f.name}</div>
                            {f.description && (
                              <div className="text-xs text-slate-400 mt-0.5">{f.description}</div>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </section>

              {/* 灯色规则 */}
              <section className="bg-white rounded-lg border border-slate-200">
                <div className="px-5 py-4 border-b border-slate-100 flex items-center gap-2">
                  <Palette className="h-4 w-4 text-slate-500" />
                  <h2 className="text-sm font-medium text-slate-700">灯色规则</h2>
                </div>
                <div className="p-5">
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                    {Object.entries(schema.color_rules).map(([color, rule]) => (
                      <div
                        key={color}
                        className="border border-slate-200 rounded-md p-3 flex items-center gap-3"
                      >
                        <span
                          className={`h-4 w-4 rounded-full shrink-0 ${COLOR_PREVIEW[color] || 'bg-slate-300'}`}
                        />
                        <div className="min-w-0">
                          <div className="text-sm font-medium text-slate-700">
                            {rule.icon} {rule.label}
                          </div>
                          <div className="text-xs text-slate-400 font-mono">{color}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </section>

              {/* 分类规则 */}
              <section className="bg-white rounded-lg border border-slate-200">
                <div className="px-5 py-4 border-b border-slate-100 flex items-center gap-2">
                  <Tag className="h-4 w-4 text-slate-500" />
                  <h2 className="text-sm font-medium text-slate-700">输出分类规则</h2>
                </div>
                <div className="p-5">
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                    {Object.entries(schema.classification_rules).map(([key, rule]) => (
                      <div
                        key={key}
                        className="border border-slate-200 rounded-md p-3"
                      >
                        <div className="flex items-center gap-2 mb-1">
                          <span
                            className={`h-3 w-3 rounded-full ${COLOR_PREVIEW[rule.color] || 'bg-slate-300'}`}
                          />
                          <span className="text-sm font-medium text-slate-700">{rule.label}</span>
                          {rule.response_level && (
                            <span className="text-2xs px-1.5 py-0.5 bg-slate-100 border border-slate-200 rounded text-slate-500">
                              {rule.response_level}
                            </span>
                          )}
                        </div>
                        <div className="text-xs text-slate-400 font-mono">{key}</div>
                      </div>
                    ))}
                  </div>
                </div>
              </section>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
