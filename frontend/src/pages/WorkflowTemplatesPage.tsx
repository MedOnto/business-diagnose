// 审批流模板中心 - P0-3 多项目支撑（2026-07-25 招待费聚焦）
// 4 子区业务视图：
//   ① 模板列表 - 项目级 + 全局默认
//   ② 多级阶段管理 - 阶段顺序、审批人、SLA
//   ③ Case 解析 - 输入 case_id，查看多级审批流
//   ④ 审批人映射 - 解析每级具体审批人
import { useEffect, useState, useCallback } from 'react';
import {
  GitBranch, ListOrdered, Workflow, UserCheck, Loader2, AlertCircle,
  ChevronRight, Search,
} from 'lucide-react';
import { api } from '@/services/api';
import { Skeleton } from '@/components/Skeleton';
import { showToast } from '@/components/Toast';

type Section = 'list' | 'stages' | 'resolve' | 'approvers';

const SECTIONS: Array<{ key: Section; label: string; icon: typeof GitBranch }> = [
  { key: 'list', label: '模板列表', icon: GitBranch },
  { key: 'stages', label: '多级阶段', icon: ListOrdered },
  { key: 'resolve', label: 'Case 解析', icon: Workflow },
  { key: 'approvers', label: '审批人映射', icon: UserCheck },
];

const FLOW_TYPE_BADGE: Record<string, string> = {
  C: 'bg-blue-50 text-blue-700 border-blue-200',
  A: 'bg-violet-50 text-violet-700 border-violet-200',
  B: 'bg-amber-50 text-amber-700 border-amber-200',
};

interface Template {
  id: string;
  code: string;
  name: string;
  flow_type: string;
  project_id: string | null;
  is_default: number;
  sla_hours: number;
  subject_role?: string;
  approver_role?: string;
  cc_roles?: string[];
  description?: string;
  stages?: Array<Record<string, unknown>>;
}

interface Case {
  id: string;
  case_code?: string;
  subject_id?: string;
}

export default function WorkflowTemplatesPage() {
  const [section, setSection] = useState<Section>('list');
  const [templates, setTemplates] = useState<Template[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchTemplates = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = (await api.workflowTemplates.list()) as unknown as Array<Record<string, unknown>>;
      setTemplates(
        res.map((t) => ({
          id: String(t.id ?? ''),
          code: String(t.code ?? ''),
          name: String(t.name ?? ''),
          flow_type: String(t.flow_type ?? 'C'),
          project_id: (t.project_id as string | null) ?? null,
          is_default: Number(t.is_default ?? 0),
          sla_hours: Number(t.sla_hours ?? 48),
          subject_role: (t.subject_role as string | undefined) ?? undefined,
          approver_role: (t.approver_role as string | undefined) ?? undefined,
          cc_roles: t.cc_roles as string[] | undefined,
          description: (t.description as string | undefined) ?? undefined,
          stages: t.stages as Array<Record<string, unknown>> | undefined,
        }))
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchTemplates();
  }, [fetchTemplates]);

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-slate-200 bg-white px-6 py-4">
        <div className="flex items-center gap-3">
          <div className="rounded-lg bg-gradient-to-br from-sky-500 to-indigo-500 p-2">
            <GitBranch className="h-5 w-5 text-white" />
          </div>
          <div>
            <h1 className="text-xl font-semibold text-slate-900">审批流模板中心</h1>
            <p className="text-sm text-slate-500">
              多项目支撑 · 多级审批 · 项目级 + 全局默认双层
            </p>
          </div>
        </div>
        <div className="mt-4 flex gap-2">
          {SECTIONS.map((s) => {
            const Icon = s.icon;
            return (
              <button
                key={s.key}
                onClick={() => setSection(s.key)}
                className={`flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                  section === s.key
                    ? 'bg-sky-50 text-sky-700'
                    : 'text-slate-600 hover:bg-slate-50'
                }`}
              >
                <Icon className="h-4 w-4" />
                {s.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="min-w-0 flex-1">
        {section === 'list' && (
          <TemplateListSection
            templates={templates} loading={loading} error={error} onRefresh={fetchTemplates}
          />
        )}
        {section === 'stages' && <StagesSection templates={templates} />}
        {section === 'resolve' && <ResolveSection />}
        {section === 'approvers' && <ApproversSection />}
      </div>
    </div>
  );
}

// ============ 子区 1：模板列表 ============
function TemplateListSection({
  templates, loading, error, onRefresh,
}: {
  templates: Template[]; loading: boolean; error: string | null; onRefresh: () => void;
}) {
  return (
    <div>
      <div className="mb-4 flex justify-end">
        <button
          onClick={onRefresh}
          className="rounded-md bg-slate-100 px-3 py-1 text-sm text-slate-600 hover:bg-slate-200"
        >
          刷新
        </button>
      </div>
      {loading ? (
        <Skeleton lines={5} />
      ) : error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-rose-700">
          <AlertCircle className="mr-2 inline h-4 w-4" /> {error}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {templates.map((t) => (
            <div key={t.id} className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="flex items-start justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    <span className={`rounded border px-2 py-0.5 text-xs font-bold ${FLOW_TYPE_BADGE[t.flow_type] || ''}`}>
                      {t.flow_type}
                    </span>
                    <span className="text-base font-semibold text-slate-900">{t.name}</span>
                    {t.is_default === 1 && (
                      <span className="rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs text-emerald-700">
                        DEFAULT
                      </span>
                    )}
                  </div>
                  <div className="mt-1 text-sm text-slate-500">
                    <code className="rounded bg-slate-100 px-1">{t.code}</code>
                    <span className="ml-3 text-slate-400">
                      {t.project_id ? `项目: ${t.project_id}` : '全局默认'}
                    </span>
                  </div>
                  {t.description && (
                    <div className="mt-2 text-sm text-slate-600">{t.description}</div>
                  )}
                  <div className="mt-2 flex gap-3 text-xs text-slate-500">
                    <span>SLA: {t.sla_hours}h</span>
                    {t.subject_role && <span>发起: {t.subject_role}</span>}
                    {t.approver_role && <span>审批: {t.approver_role}</span>}
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ============ 子区 2：多级阶段 ============
function StagesSection({ templates }: { templates: Template[] }) {
  const [selectedId, setSelectedId] = useState<string>('');
  const [stages, setStages] = useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (templates.length > 0 && !selectedId) {
      setSelectedId(templates[0].id);
    }
  }, [templates, selectedId]);

  useEffect(() => {
    if (!selectedId) return;
    setLoading(true);
    api.workflowTemplates.get(selectedId)
      .then((res) => setStages(res.stages || []))
      .catch(() => setStages([]))
      .finally(() => setLoading(false));
  }, [selectedId]);

  const selectedTemplate = templates.find((t) => t.id === selectedId);

  return (
    <div>
      <div className="mb-4 rounded-lg border border-slate-200 bg-white p-4">
        <label className="text-sm text-slate-600">选择模板：</label>
        <select
          value={selectedId}
          onChange={(e) => setSelectedId(e.target.value)}
          className="ml-2 rounded-md border border-slate-200 px-2 py-1 text-sm"
        >
          {templates.map((t) => (
            <option key={t.id} value={t.id}>
              [{t.flow_type}] {t.name}
            </option>
          ))}
        </select>
      </div>

      {selectedTemplate && (
        <div className="mb-4 rounded-lg border border-slate-200 bg-white p-4">
          <div className="text-sm">
            <span className="font-semibold">{selectedTemplate.name}</span>
            <span className="ml-2 text-slate-500">共 {stages.length} 个审批阶段</span>
          </div>
        </div>
      )}

      {loading ? (
        <Skeleton lines={3} />
      ) : stages.length === 0 ? (
        <div className="rounded-lg border border-slate-200 bg-white p-12 text-center text-slate-400">
          该模板暂无审批阶段
        </div>
      ) : (
        <div className="space-y-2">
          {stages.map((s, i) => (
            <div key={String(s.id)} className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="flex items-center gap-3">
                <div className="flex h-8 w-8 items-center justify-center rounded-full bg-sky-100 text-sky-700">
                  {i + 1}
                </div>
                <ChevronRight className="h-4 w-4 text-slate-400" />
                <div className="flex-1">
                  <div className="font-semibold text-slate-900">{String(s.stage_name)}</div>
                  <div className="mt-1 flex flex-wrap gap-3 text-xs text-slate-500">
                    <span>角色: <code className="rounded bg-slate-100 px-1">{String(s.approver_role)}</code></span>
                    {s.approver_position_type ? (
                      <span>岗位: <code className="rounded bg-slate-100 px-1">{String(s.approver_position_type)}</code></span>
                    ) : null}
                    <span>SLA: {String(s.sla_hours)}h</span>
                    <span>自动同意: {s.allow_auto_approve ? '是' : '否'}</span>
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ============ 子区 3：Case 解析 ============
function ResolveSection() {
  const [caseId, setCaseId] = useState('');
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(false);
  const [cases, setCases] = useState<Case[]>([]);

  useEffect(() => {
    api.cases.list({ size: 30 }).then((res) => {
      setCases((res.items as unknown as Case[]).slice(0, 30));
    }).catch(() => setCases([]));
  }, []);

  const handleResolve = async () => {
    if (!caseId) {
      showToast('请输入 case_id', 'warning');
      return;
    }
    setLoading(true);
    try {
      const res = await api.workflowTemplates.resolve(caseId);
      setResult(res);
    } catch (e) {
      showToast(e instanceof Error ? e.message : '解析失败', 'error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <div className="mb-4 rounded-lg border border-slate-200 bg-white p-4">
        <h3 className="mb-2 text-sm font-semibold text-slate-700">输入 Case ID</h3>
        <div className="flex gap-2">
          <input
            type="text"
            value={caseId}
            onChange={(e) => setCaseId(e.target.value)}
            placeholder="case_xxx 或 case_e2e_xxx"
            className="flex-1 rounded-md border border-slate-200 px-3 py-1.5 text-sm"
          />
          <button
            onClick={handleResolve}
            disabled={loading}
            className="flex items-center gap-2 rounded-md bg-sky-600 px-4 py-1.5 text-sm text-white hover:bg-sky-700 disabled:opacity-50"
          >
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
            解析
          </button>
        </div>
        {cases.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1">
            <span className="text-xs text-slate-500">最近案例：</span>
            {cases.slice(0, 5).map((c) => (
              <button
                key={c.id}
                onClick={() => setCaseId(c.id)}
                className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600 hover:bg-slate-200"
              >
                {c.id}
              </button>
            ))}
          </div>
        )}
      </div>

      {result && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50/30 p-4">
          <div className="flex items-center gap-3">
            <Workflow className="h-5 w-5 text-emerald-600" />
            <div>
              <div className="text-base font-semibold text-slate-900">{String(result.template_code)}</div>
              <div className="text-sm text-slate-600">
                流程: {String(result.flow_type)} · 来源: <code className="rounded bg-white px-1">{String(result.source)}</code>
                {result.is_project_specific ? ' · 项目级' : ' · 全局'}
              </div>
            </div>
          </div>
          {result.description ? (
            <div className="mt-2 text-sm text-slate-600">{String(result.description)}</div>
          ) : null}
          {Array.isArray(result.stages) && result.stages.length > 0 && (
            <div className="mt-3 border-t border-emerald-200 pt-3">
              <div className="mb-2 text-xs font-semibold text-slate-600">审批阶段：</div>
              {(result.stages as Array<Record<string, unknown>>).map((s, i) => (
                <div key={i} className="mb-1 flex items-center gap-2 text-sm">
                  <span className="flex h-6 w-6 items-center justify-center rounded-full bg-sky-100 text-xs text-sky-700">
                    {i + 1}
                  </span>
                  <span className="font-medium">{String(s.stage_name)}</span>
                  <span className="text-slate-500">· {String(s.approver_role)}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ============ 子区 4：审批人映射 ============
function ApproversSection() {
  const [caseId, setCaseId] = useState('');
  const [result, setResult] = useState<{
    flow: Record<string, unknown>;
    approvers: Array<Record<string, unknown>>;
  } | null>(null);
  const [loading, setLoading] = useState(false);

  const handleResolve = async () => {
    if (!caseId) {
      showToast('请输入 case_id', 'warning');
      return;
    }
    setLoading(true);
    try {
      const res = await api.workflowTemplates.resolveWithApprovers(caseId);
      setResult(res);
    } catch (e) {
      showToast(e instanceof Error ? e.message : '解析失败', 'error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <div className="mb-4 rounded-lg border border-slate-200 bg-white p-4">
        <h3 className="mb-2 text-sm font-semibold text-slate-700">输入 Case ID（解析每级具体审批人）</h3>
        <div className="flex gap-2">
          <input
            type="text"
            value={caseId}
            onChange={(e) => setCaseId(e.target.value)}
            placeholder="case_xxx"
            className="flex-1 rounded-md border border-slate-200 px-3 py-1.5 text-sm"
          />
          <button
            onClick={handleResolve}
            disabled={loading}
            className="flex items-center gap-2 rounded-md bg-sky-600 px-4 py-1.5 text-sm text-white hover:bg-sky-700 disabled:opacity-50"
          >
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <UserCheck className="h-4 w-4" />}
            解析审批人
          </button>
        </div>
      </div>

      {result && (
        <div>
          <div className="mb-3 rounded-lg border border-slate-200 bg-white p-3 text-sm">
            模板: <code className="rounded bg-slate-100 px-1">{String(result.flow.template_code)}</code>
            <span className="ml-3 text-slate-500">来源: {String(result.flow.source)}</span>
          </div>
          {result.approvers.length === 0 ? (
            <div className="rounded-lg border border-slate-200 bg-white p-12 text-center text-slate-400">
              未配置阶段
            </div>
          ) : (
            <div className="space-y-2">
              {result.approvers.map((a, i) => (
                <div key={i} className="rounded-lg border border-slate-200 bg-white p-4">
                  <div className="flex items-center gap-3">
                    <div className="flex h-8 w-8 items-center justify-center rounded-full bg-violet-100 text-violet-700">
                      {String(a.stage_order)}
                    </div>
                    <div className="flex-1">
                      <div className="font-semibold text-slate-900">{String(a.stage_name)}</div>
                      <div className="text-xs text-slate-500">
                        角色: <code className="rounded bg-slate-100 px-1">{String(a.approver_role)}</code>
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="text-sm font-medium text-slate-900">
                        {String(a.person_name || '未解析')}
                      </div>
                      <div className="text-xs text-slate-400">
                        {String(a.person_id || '-').slice(0, 16)}
                      </div>
                    </div>
                    <div className={`rounded border px-2 py-0.5 text-xs ${
                      a.source === 'resolved' ? 'border-emerald-200 bg-emerald-50 text-emerald-700' :
                      a.source === 'fallback' ? 'border-amber-200 bg-amber-50 text-amber-700' :
                      'border-slate-200 bg-slate-50 text-slate-600'
                    }`}>
                      {String(a.source)}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
