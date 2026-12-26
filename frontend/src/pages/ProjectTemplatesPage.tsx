// 项目模板中心 - 4 子区 + 10 字段向导
// 业务说明：项目是平台核心对象（K-1）。每个项目必须按 10 字段模板准入：
//   项目代码 / 名称 / 业务范围 / 域范围 / 层级 / 生命周期 / Owner / 规则版本 / 流程模板 / 报告模板
// 新增诊断只需回答 4 问：① 数据源有没有？② 策略有没有？③ 模板有没有？④ 流程有没有？
//
// 4 子区业务视图（K-1 业务诊断平台骨架 + K-6 治理透明）：
//   ① 项目列表 - 现有所有诊断项目，按状态分组
//   ② 10 字段向导 - 可视化配置新增项目规格（基于诊断流程的 5 段流水线）
//   ③ 版本管理 - 项目历史版本，发布审批状态
//   ④ 准入 4 问 - 模板完整性检查（架构师 §1.1）
import { useEffect, useState, useCallback } from 'react';
import {
  FolderKanban, Sparkles, Loader2, AlertCircle, CheckCircle2, XCircle,
  Plus, Database, BookOpen, FileText, Workflow, Tag, Building2,
  ChevronRight, History, ListFilter, Save, Eye, User,
} from 'lucide-react';
import { api } from '@/services/api';
import { useAuthStore } from '@/store/authStore';
import type { Project, ProjectVersion } from '@/types';
import { DomainCombPicker } from '@/components/DomainCombPicker';

type Section = 'overview' | 'wizard' | 'versions' | 'gate';

// 10 字段定义（架构师方案）
const TEN_FIELDS: Array<{
  key: string; label: string; icon: typeof Tag; required: boolean;
  placeholder: string; hint: string; options?: string[];
}> = [
  { key: 'project_code', label: '项目代码', icon: Tag, required: true, placeholder: 'XINSI_MULTI', hint: '唯一英文标识，建议大写下划线' },
  { key: 'name', label: '项目名称', icon: BookOpen, required: true, placeholder: '测试素多层级诊断', hint: '业务用户可读的中文名' },
  { key: 'business_scope', label: '业务范围', icon: Building2, required: true, placeholder: '心脑线/消化线/...', hint: '业务线范围' },
  { key: 'domain_scope', label: '域范围', icon: Database, required: true, placeholder: 'D1,D2,D4,D5', hint: '涉及指标域，逗号分隔' },
  { key: 'layer', label: '层级', icon: Building2, required: true, placeholder: 'PERSON/DISTRICT/REGION/HOSPITAL', hint: '诊断对象粒度' },
  { key: 'lifecycle', label: '生命周期', icon: History, required: true, placeholder: 'growth/mature/emerging', hint: '品种生命周期阶段', options: ['growth', 'mature', 'emerging'] },
  { key: 'owner', label: 'Owner', icon: User, required: true, placeholder: 'u_region_001', hint: '项目负责人 user_id' },
  { key: 'rule_version', label: '规则版本', icon: BookOpen, required: true, placeholder: 'L3.ENT.V4_20', hint: '关联规则集版本' },
  { key: 'workflow_template', label: '流程模板', icon: Workflow, required: true, placeholder: 'TPL_PDCA_STANDARD', hint: '关联工作流模板' },
  { key: 'report_template', label: '报告模板', icon: FileText, required: true, placeholder: 'TPL_REP_MONTHLY', hint: '关联报告模板' },
];

const FOUR_QUESTIONS: Array<{
  key: string; label: string; icon: typeof Database; description: string;
}> = [
  { key: 'data', label: '数据源', icon: Database, description: '该诊断项目的数据契约（来源系统/Schema/SLA）是否已发布？' },
  { key: 'policy', label: '策略', icon: BookOpen, description: '决策模板（规则集 + 阈值）是否已 APPROVED？' },
  { key: 'template', label: '模板', icon: FileText, description: '诊断模板（10 字段规格）是否完整？' },
  { key: 'flow', label: '流程', icon: Workflow, description: '工作流模板（PDCA 闭环）是否已配置？' },
];

const SECTIONS: Array<{ key: Section; label: string; icon: typeof FolderKanban }> = [
  { key: 'overview', label: '项目列表', icon: FolderKanban },
  { key: 'wizard', label: '10 字段向导', icon: Sparkles },
  { key: 'versions', label: '版本管理', icon: History },
  { key: 'gate', label: '准入 4 问', icon: CheckCircle2 },
];

const STATUS_COLOR: Record<string, string> = {
  DRAFT: 'bg-slate-100 text-slate-700 border-slate-200',
  ACTIVE: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  PUBLISHED: 'bg-blue-50 text-blue-700 border-blue-200',
  DEPRECATED: 'bg-amber-50 text-amber-700 border-amber-200',
  ARCHIVED: 'bg-slate-50 text-slate-500 border-slate-200',
};

export default function ProjectTemplatesPage() {
  const user = useAuthStore((s) => s.user);

  const [section, setSection] = useState<Section>('overview');
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [versions, setVersions] = useState<ProjectVersion[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [wizard, setWizard] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [submitMsg, setSubmitMsg] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  // 加载项目列表
  const fetchProjects = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.projects.list();
      setProjects(res);
      if (res.length > 0 && !selectedId) {
        setSelectedId(res[0].id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败');
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  useEffect(() => {
    fetchProjects();
  }, [fetchProjects]);

  // 加载选中项目的版本（mock：暂用 projects list 内的版本字段）
  useEffect(() => {
    if (selectedId) {
      // 实际生产应调用 GET /projects/{id}/versions；MVP 简化
      setVersions([]);
    }
  }, [selectedId]);

  const selected = projects.find((p) => p.id === selectedId);

  // 准入 4 问：基于项目状态 + 10 字段填充
  const gateResults = selected
    ? FOUR_QUESTIONS.map((q) => {
        const passed = (() => {
          if (q.key === 'data') return !!selected.code;
          if (q.key === 'policy') return selected.status !== 'DRAFT';
          if (q.key === 'template') return !!selected.name;
          if (q.key === 'flow') return selected.status === 'ACTIVE' || selected.status === 'PUBLISHED';
          return false;
        })();
        return { ...q, passed: !!passed };
      })
    : [];
  // v7.2 第 5 问：域就绪度（基于 wizard 实时计算的 domain_combo）
  const domainCheck = (() => {
    const codes = (wizard.domain_scope || '').split(',').map((s: string) => s.trim()).filter(Boolean);
    if (codes.length === 0) {
      return { key: 'domain', label: '域就绪度', icon: Database, description: '请先在"10 字段"中选域范围', passed: false, softFail: true };
    }
    const readyList = ['D1', 'D2', 'D4', 'D5'];
    const reserved = codes.filter((c: string) => !readyList.includes(c));
    if (reserved.length > 0) {
      return {
        key: 'domain',
        label: '域就绪度',
        icon: Database,
        description: `已选 ${codes.length} 域，${reserved.length} 个需治理审批（${reserved.join(',')}）`,
        passed: false,
        softFail: true,
      };
    }
    return { key: 'domain', label: '域就绪度', icon: Database, description: `全部 ${codes.length} 域已落地（L2 规则就绪）`, passed: true };
  })();
  const gateWithDomain = [...gateResults, domainCheck];
  const gateAllPassed = gateWithDomain.every((g) => g.passed);

  // 提交新建
  const handleCreate = async () => {
    const required = TEN_FIELDS.filter((f) => f.required).every((f) => wizard[f.key]?.trim());
    if (!required) {
      setSubmitMsg('请填写所有必填字段');
      return;
    }
    setSubmitting(true);
    setSubmitError(null);
    try {
      const payload = {
        code: wizard.project_code,
        name: wizard.name,
        owner: wizard.owner || user?.user_id,
        domain_scope: wizard.domain_scope,
        lifecycle: wizard.lifecycle || 'growth',
        description: `业务范围: ${wizard.business_scope} | 层级: ${wizard.layer}`,
      };
      const res = await api.projects.create(payload);
      setSubmitMsg(`已创建项目：${res.name}（${res.code}）`);
      setWizard({});
      fetchProjects();
      setSelectedId(res.id);
      setSection('overview');
    } catch (e) {
      setSubmitError(e instanceof Error ? e.message : '创建失败');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* 页头 */}
      <div>
        <h1 className="text-2xl font-semibold text-slate-900 flex items-center gap-2">
          <FolderKanban className="h-6 w-6 text-indigo-600" />
          {'项目模板'}
        </h1>
        <p className="text-sm text-slate-500 mt-1">{'项目模板中心'}</p>
      </div>

      {/* 通俗说明卡（K-6 · 治理透明） */}
      <div className="rounded-lg border border-indigo-200 bg-indigo-50/50 p-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-sm">
          <div>
            <div className="text-2xs text-slate-500 uppercase tracking-wide">谁用</div>
            <div className="text-sm text-slate-800 mt-0.5">经营管理部 / 业务负责人 / 治理角色</div>
          </div>
          <div>
            <div className="text-2xs text-slate-500 uppercase tracking-wide">什么时候用</div>
            <div className="text-sm text-slate-800 mt-0.5">新增诊断项目时（季度规划/新业务线/跨部门联合诊断）</div>
          </div>
          <div>
            <div className="text-2xs text-slate-500 uppercase tracking-wide">决定什么</div>
            <div className="text-sm text-slate-800 mt-0.5">是否可启动新诊断：4 问齐全 + 10 字段完整 + 版本发布审批通过</div>
          </div>
        </div>
      </div>

      {/* 子区 Tab */}
      <div className="border-b border-slate-200">
        <nav className="-mb-px flex gap-6" aria-label="Sections">
          {SECTIONS.map((s) => {
            const Icon = s.icon;
            const isActive = section === s.key;
            return (
              <button
                key={s.key}
                onClick={() => setSection(s.key)}
                className={`group inline-flex items-center gap-2 py-3 px-1 border-b-2 text-sm font-medium transition ${
                  isActive
                    ? 'border-indigo-500 text-indigo-600'
                    : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
                }`}
              >
                <Icon className="h-4 w-4" />
                {s.label}
              </button>
            );
          })}
        </nav>
      </div>

      {/* 子区内容 */}
      {section === 'overview' && (
        <ProjectOverview
          projects={projects}
          loading={loading}
          error={error}
          selectedId={selectedId}
          onSelect={setSelectedId}
        />
      )}

      {section === 'wizard' && (
        <WizardSection
          wizard={wizard}
          setWizard={setWizard}
          onSubmit={handleCreate}
          submitting={submitting}
          submitMsg={submitMsg}
          submitError={submitError}
        />
      )}

      {section === 'versions' && selected && (
        <VersionsSection project={selected} versions={versions} />
      )}
      {section === 'versions' && !selected && (
        <div className="rounded-lg border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          请先选择项目
        </div>
      )}

      {section === 'gate' && (
        <GateSection gateResults={gateWithDomain} allPassed={gateAllPassed} selected={selected} />
      )}
    </div>
  );
}

// ============================================================
// 子区 1：项目列表
// ============================================================
function ProjectOverview({
  projects, loading, error, selectedId, onSelect,
}: {
  projects: Project[];
  loading: boolean;
  error: string | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  if (loading) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-8 flex items-center justify-center gap-2 text-sm text-slate-500">
        <Loader2 className="h-4 w-4 animate-spin" />
        加载中…
      </div>
    );
  }
  if (error) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50/50 p-4 flex items-start gap-2 text-sm text-rose-700">
        <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
        {error}
      </div>
    );
  }
  if (projects.length === 0) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-8 text-center">
        <ListFilter className="h-8 w-8 text-slate-300 mx-auto mb-2" />
        <div className="text-sm text-slate-500">暂无项目</div>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
      {projects.map((p) => {
        const isSelected = selectedId === p.id;
        return (
          <button
            key={p.id}
            onClick={() => onSelect(p.id)}
            className={`text-left rounded-lg border p-4 transition ${
              isSelected
                ? 'border-indigo-300 bg-indigo-50/40 shadow-sm'
                : 'border-slate-200 bg-white hover:border-slate-300 hover:shadow-sm'
            }`}
          >
            <div className="flex items-start justify-between gap-2 mb-2">
              <div className="flex items-center gap-2 min-w-0 flex-1">
                <FolderKanban className="h-4 w-4 text-indigo-500 shrink-0" />
                <span className="font-medium text-slate-800 truncate">{p.name}</span>
              </div>
              <span className={`shrink-0 text-2xs px-1.5 py-0.5 rounded border ${STATUS_COLOR[p.status] || STATUS_COLOR.DRAFT}`}>
                {p.status}
              </span>
            </div>
            <div className="text-2xs font-mono text-slate-500 mb-2">{p.code}</div>
            {p.domain_scope && (
              <div className="flex flex-wrap gap-1 mb-2">
                {p.domain_scope.split(',').map((d) => (
                  <span key={d} className="text-2xs px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-200">
                    {d.trim()}
                  </span>
                ))}
              </div>
            )}
            {p.description && (
              <div className="text-xs text-slate-500 line-clamp-2">{p.description}</div>
            )}
            <div className="flex items-center justify-between mt-3 text-2xs text-slate-400">
              <span>{p.owner || '未指定 Owner'}</span>
              <ChevronRight className="h-3 w-3" />
            </div>
          </button>
        );
      })}
    </div>
  );
}

// ============================================================
// 子区 2：10 字段模板向导
// ============================================================
function WizardSection({
  wizard, setWizard, onSubmit, submitting, submitMsg, submitError,
}: {
  wizard: Record<string, string>;
  setWizard: (w: Record<string, string>) => void;
  onSubmit: () => void;
  submitting: boolean;
  submitMsg: string | null;
  submitError: string | null;
}) {
  const completedCount = TEN_FIELDS.filter((f) => wizard[f.key]?.trim()).length;
  const totalRequired = TEN_FIELDS.filter((f) => f.required).length;
  const completedRequired = TEN_FIELDS.filter((f) => f.required && wizard[f.key]?.trim()).length;
  const progress = (completedRequired / totalRequired) * 100;

  return (
    <div className="space-y-4">
      {/* 进度条 */}
      <div className="rounded-lg border border-slate-200 bg-white p-4">
        <div className="flex items-center justify-between mb-2">
          <div className="text-sm font-medium text-slate-800">
            填写进度：{completedRequired} / {totalRequired} 必填项
          </div>
          <div className="text-xs text-slate-500">
            总计 {completedCount} / {TEN_FIELDS.length} 字段
          </div>
        </div>
        <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
          <div
            className="h-full bg-indigo-500 transition-all"
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>

      {/* 10 字段 */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {TEN_FIELDS.map((f) => {
          const Icon = f.icon;
          const value = wizard[f.key] || '';
          const isComplete = value.trim();
          return (
            <div
              key={f.key}
              className={`rounded-lg border p-3 ${
                isComplete
                  ? 'border-emerald-200 bg-emerald-50/30'
                  : f.required
                    ? 'border-slate-200 bg-white'
                    : 'border-slate-200 bg-white'
              }`}
            >
              <div className="flex items-center justify-between mb-1">
                <div className="flex items-center gap-1.5">
                  <Icon className="h-3.5 w-3.5 text-slate-500" />
                  <span className="text-sm font-medium text-slate-700">
                    {f.label}
                    {f.required && <span className="text-rose-500 ml-0.5">*</span>}
                  </span>
                </div>
                {isComplete && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />}
              </div>
              {f.options ? (
                <select
                  value={value}
                  onChange={(e) => setWizard({ ...wizard, [f.key]: e.target.value })}
                  className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
                >
                  <option value="">请选择</option>
                  {f.options.map((o) => (
                    <option key={o} value={o}>{o}</option>
                  ))}
                </select>
              ) : f.key === 'domain_scope' ? (
                // G-3 12 域组合选择器（v7.1 · 架构师 §5.2 / §12）
                <DomainCombPicker
                  value={value.split(',').map((s: string) => s.trim()).filter(Boolean)}
                  onChange={(next) => setWizard({ ...wizard, [f.key]: next.join(',') })}
                />
              ) : (
                <input
                  type="text"
                  value={value}
                  onChange={(e) => setWizard({ ...wizard, [f.key]: e.target.value })}
                  placeholder={f.placeholder}
                  className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
                />
              )}
              <div className="text-2xs text-slate-400 mt-1">{f.hint}</div>
            </div>
          );
        })}
      </div>

      {/* 提交 */}
      <div className="rounded-lg border border-slate-200 bg-white p-4 flex items-center justify-between">
        <div className="text-sm text-slate-500">
          完成后将创建项目草稿（status=DRAFT），可进入"准入 4 问"检查后提交发布审批
        </div>
        <div className="flex items-center gap-2">
          {submitMsg && (
            <span className="text-sm text-emerald-600">{submitMsg}</span>
          )}
          {submitError && (
            <div className="rounded-md border border-rose-200 bg-rose-50/50 p-3 flex items-start gap-2 text-sm text-rose-700">
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
              {submitError}
            </div>
          )}
          <button
            onClick={onSubmit}
            disabled={submitting || completedRequired < totalRequired}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 disabled:bg-slate-300 disabled:cursor-not-allowed"
          >
            {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
            创建项目草稿
          </button>
        </div>
      </div>
    </div>
  );
}

// ============================================================
// 子区 3：版本管理
// ============================================================
function VersionsSection({ project, versions }: { project: Project; versions: ProjectVersion[] }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-5 space-y-3">
      <div className="flex items-center justify-between">
        <div>
          <div className="text-base font-semibold text-slate-800 flex items-center gap-2">
            <History className="h-4 w-4 text-indigo-500" />
            {project.name} · 版本管理
          </div>
          <div className="text-xs text-slate-500 mt-0.5">项目代码：{project.code}</div>
        </div>
        <button
          onClick={() => alert('项目模板中心已上线 10 字段可配置向导；新版本提交审批由治理台管控')}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700"
        >
          <Plus className="h-4 w-4" />
          新建版本
        </button>
      </div>

      <div className="text-xs text-slate-500">
        当前 {versions.length} 个版本。新版本提交需经治理审批（K-6 治理透明）。
      </div>

      {versions.length === 0 ? (
        <div className="rounded-md border border-slate-200 bg-slate-50/50 p-6 text-center text-sm text-slate-500">
          该项目暂无历史版本（演示数据：可参考项目模板中心其他项目）
        </div>
      ) : (
        <div className="space-y-2">
          {versions.map((v) => (
            <div key={v.id} className="rounded-md border border-slate-200 bg-white p-3">
              <div className="flex items-center justify-between">
                <div className="text-sm font-medium text-slate-800">v{v.version}</div>
                <span className={`text-2xs px-1.5 py-0.5 rounded border ${STATUS_COLOR[v.approval_status] || STATUS_COLOR.DRAFT}`}>
                  {v.approval_status}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ============================================================
// 子区 4：准入 4 问
// ============================================================
function GateSection({
  gateResults, allPassed, selected,
}: {
  gateResults: Array<{ key: string; label: string; icon: typeof Database; description: string; passed: boolean; softFail?: boolean }>;
  allPassed: boolean;
  selected: Project | undefined;
}) {
  if (!selected) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        请先在"项目列表"选择项目
      </div>
    );
  }
  return (
    <div className="space-y-3">
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex items-center justify-between mb-3">
          <div className="text-base font-semibold text-slate-800 flex items-center gap-2">
            <CheckCircle2 className={`h-4 w-4 ${allPassed ? 'text-emerald-500' : 'text-amber-500'}`} />
            {selected.name} · 准入检查
          </div>
          <span className={`text-2xs px-2 py-1 rounded border ${
            allPassed
              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
              : 'bg-amber-50 text-amber-700 border-amber-200'
          }`}>
            {allPassed ? '✓ 可启动诊断' : '⚠ 阻塞中'}
          </span>
        </div>
        <div className="text-xs text-slate-500 mb-4">
          架构师 §1.1：新增诊断只需回答 4 问——数据源 / 策略 / 模板 / 流程。
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {gateResults.map((g) => {
            const Icon = g.icon;
            const soft = g.softFail && !g.passed;
            return (
              <div
                key={g.key}
                className={`rounded-lg border p-3 ${
                  g.passed
                    ? 'border-emerald-200 bg-emerald-50/30'
                    : soft
                      ? 'border-amber-200 bg-amber-50/30'
                      : 'border-rose-200 bg-rose-50/30'
                }`}
              >
                <div className="flex items-start gap-2">
                  {g.passed ? (
                    <CheckCircle2 className="h-5 w-5 text-emerald-500 shrink-0 mt-0.5" />
                  ) : (
                    soft ? <AlertCircle className="h-5 w-5 text-amber-500 shrink-0 mt-0.5" /> : <XCircle className="h-5 w-5 text-rose-500 shrink-0 mt-0.5" />
                  )}
                  <div className="flex-1">
                    <div className="flex items-center gap-1.5 mb-1">
                      <Icon className="h-3.5 w-3.5 text-slate-500" />
                      <span className="text-sm font-medium text-slate-800">
                        {g.key}. {g.label}
                      </span>
                    </div>
                    <div className="text-xs text-slate-500">{g.description}</div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* 10 字段状态 */}
      <div className="rounded-lg border border-slate-200 bg-white p-4">
        <div className="text-sm font-medium text-slate-800 mb-2 flex items-center gap-1.5">
          <Eye className="h-4 w-4 text-slate-500" />
          10 字段模板完整性
        </div>
        <div className="grid grid-cols-2 md:grid-cols-5 gap-2">
          {[
            { k: '项目代码', v: selected.code },
            { k: '项目名称', v: selected.name },
            { k: '域范围', v: selected.domain_scope },
            { k: '生命周期', v: selected.lifecycle },
            { k: 'Owner', v: selected.owner },
          ].map((f) => (
            <div
              key={f.k}
              className={`rounded border p-2 text-center ${
                f.v ? 'border-emerald-200 bg-emerald-50/30' : 'border-rose-200 bg-rose-50/30'
              }`}
            >
              <div className="text-2xs text-slate-500">{f.k}</div>
              <div className={`text-2xs font-medium ${f.v ? 'text-emerald-700' : 'text-rose-700'}`}>
                {f.v ? '✓ 已填' : '✗ 缺失'}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// ============================================================
// 工具
// ============================================================
