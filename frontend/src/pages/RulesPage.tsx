import { Modal } from '@/components/Modal';
// 集团业务诊断 - 规则管理页
// L1/L2/L3/L4 标签页切换 + 规则集列表 + 展开版本 + 模拟运行 Modal
// v4.20+: 版本展开支持「结构化决策表视图」+ 原始 DSL 切换
// B3 阶段：治理中心 UI 支持规则版本 CRUD（创建/编辑/发布/下线/删除）
import {
  Fragment,
  useCallback,
  useEffect,
  useState,
  type FormEvent,
  type ReactNode,
} from 'react';
import { motion } from 'framer-motion';
import {
  ChevronDown,
  ChevronRight,
  Play,
  FileCode,
  LayoutList,
  AlertCircle,
  Plus,
  Edit3,
  Trash2,
  CheckCircle2,
  PowerOff,
} from 'lucide-react';
import { api } from '@/services/api';
import { Skeleton } from '@/components/Skeleton';
import { PermissionGate } from '@/components/PermissionGate';
import { RuleAdvisorButton } from '@/components/advisor';
import type { RuleSet, RuleVersion } from '@/types';

// 规则层级
type RuleLayer = 'L1' | 'L2' | 'L3' | 'L4';

const LAYERS: { key: RuleLayer; label: string }[] = [
  { key: 'L1', label: 'L1 集团通用' },
  { key: 'L2', label: 'L2 域级通用' },
  { key: 'L3', label: 'L3 子域规则' },
  { key: 'L4', label: 'L4 例外规则' },
];

// 灯色徽章
const COLOR_BADGE: Record<string, string> = {
  GREEN: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  YELLOW: 'bg-amber-50 text-amber-700 border-amber-200',
  RED: 'bg-rose-50 text-rose-700 border-rose-200',
  BLACK: 'bg-slate-700 text-white border-slate-800',
};

// 响应级别徽章
const RESPONSE_BADGE: Record<string, string> = {
  P0: 'bg-rose-100 text-rose-800 border-rose-300',
  P1: 'bg-amber-100 text-amber-800 border-amber-300',
  P2: 'bg-sky-100 text-sky-800 border-sky-300',
};

// 版本状态徽章
function statusBadgeClass(status: string): string {
  switch (status) {
    case 'APPROVED':
      return 'bg-green-50 text-green-700 border-green-200';
    case 'PENDING':
      return 'bg-yellow-50 text-yellow-700 border-yellow-200';
    case 'DRAFT':
    default:
      return 'bg-slate-100 text-slate-600 border-slate-200';
  }
}

// 模拟运行表单
interface SimulateForm {
  ruleset_id: string;
  version_id: string;
  test_data: string;
}

// 解析后的规则类型（与 api.rules.getParsed 返回结构一致）
interface ParsedRule {
  version_id: string;
  rule_id: string;
  version_label: string;
  layer: string;
  scope: { subjectType?: string; domain?: string; subDomain?: string };
  quality_gate: { completenessGte?: number };
  inputs: string[];
  decision: Array<{
    when?: string;
    otherwise?: Record<string, unknown>;
    output: Record<string, unknown>;
  }>;
  evidence_template?: string;
  effective_period: { from?: string; to?: string };
  sub_rules: Array<{ rule_id: string; version: string; description: string }>;
  raw_dsl: string;
  parse_error: string | null;
}

export default function RulesPage() {
  const [activeLayer, setActiveLayer] = useState<RuleLayer>('L1');
  const [rulesets, setRulesets] = useState<RuleSet[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // 展开行：ruleset_id -> RuleVersion[]
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [versions, setVersions] = useState<RuleVersion[]>([]);
  const [versionsLoading, setVersionsLoading] = useState(false);

  // 解析后的规则（按 version_id 缓存）
  const [parsedMap, setParsedMap] = useState<Record<string, ParsedRule | null>>({});
  const [parsedLoadingMap, setParsedLoadingMap] = useState<Record<string, boolean>>({});

  // DSL 视图模式：'structured' (结构化) | 'raw' (原始 YAML)
  const [viewMode, setViewMode] = useState<'structured' | 'raw'>('structured');

  // 模拟运行 Modal
  const [simOpen, setSimOpen] = useState(false);
  const [simForm, setSimForm] = useState<SimulateForm>({
    ruleset_id: '',
    version_id: '',
    test_data: '{\n  "subject_id": "S001"\n}',
  });
  const [simOutput, setSimOutput] = useState<string | null>(null);
  const [simLoading, setSimLoading] = useState(false);

  // B3 阶段：规则版本编辑/新建 Modal
  const [editOpen, setEditOpen] = useState(false);
  const [editMode, setEditMode] = useState<'create' | 'update'>('create');
  const [editForm, setEditForm] = useState<{
    ruleset_id: string;
    version_id: string;
    version: string;
    dsl: string;
    change_reason: string;
  }>({
    ruleset_id: '',
    version_id: '',
    version: '1.0.0',
    dsl: '',
    change_reason: '',
  });
  const [editLoading, setEditLoading] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);

  // 通用 action loading
  const [actionLoading, setActionLoading] = useState<Record<string, boolean>>({});

  // 拉取规则集列表
  const fetchRulesets = useCallback(
    async (layer: RuleLayer) => {
      setLoading(true);
      setError(null);
      try {
        const list = await api.rules.list({ layer });
        setRulesets(list);
      } catch {
        setError('加载规则集失败');
      } finally {
        setLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    void fetchRulesets(activeLayer);
  }, [activeLayer, fetchRulesets]);

  // 展开行：拉取版本
  async function toggleExpand(ruleset: RuleSet) {
    if (expandedId === ruleset.id) {
      setExpandedId(null);
      setVersions([]);
      return;
    }
    setExpandedId(ruleset.id);
    setVersionsLoading(true);
    setVersions([]);
    try {
      const vers = await api.rules.get(ruleset.id);
      setVersions(vers);
    } catch {
      setError('加载规则版本失败');
    } finally {
      setVersionsLoading(false);
    }
  }

  // 拉取并缓存解析后的规则
  const loadParsed = useCallback(async (versionId: string) => {
    setParsedLoadingMap((m) => ({ ...m, [versionId]: true }));
    try {
      const parsed = await api.rules.getParsed(versionId);
      setParsedMap((m) => ({ ...m, [versionId]: parsed }));
    } catch {
      setParsedMap((m) => ({ ...m, [versionId]: null }));
    } finally {
      setParsedLoadingMap((m) => ({ ...m, [versionId]: false }));
    }
  }, []);

  useEffect(() => {
    versions.forEach((v) => {
      if (!(v.id in parsedMap) && !parsedLoadingMap[v.id]) {
        void loadParsed(v.id);
      }
    });
  }, [versions, parsedMap, parsedLoadingMap, loadParsed]);

  // 打开模拟运行 Modal
  function openSimulate(ruleset: RuleSet, version?: RuleVersion) {
    setSimForm({
      ruleset_id: ruleset.id,
      version_id: version?.id ?? '',
      test_data: '{\n  "subject_id": "S001"\n}',
    });
    setSimOutput(null);
    setSimOpen(true);
  }

  // 执行模拟运行（占位）
  async function submitSimulate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSimLoading(true);
    setSimOutput(null);
    try {
      // 模拟运行接口暂未实现，使用占位输出
      await new Promise((resolve) => setTimeout(resolve, 600));
      setSimOutput(
        `[模拟输出占位]\n规则集 ID: ${simForm.ruleset_id}\n版本 ID: ${
          simForm.version_id || '(默认最新)'
        }\n输入数据:\n${simForm.test_data}\n\n输出：暂未实现，等待后端规则引擎接入`
      );
    } finally {
      setSimLoading(false);
    }
  }

  // ============================================================
  // B3 阶段：规则版本 CRUD 操作
  // ============================================================

  // 打开新建版本 Modal
  function openCreateVersion(ruleset: RuleSet) {
    setEditMode('create');
    setEditForm({
      ruleset_id: ruleset.id,
      version_id: '',
      version: '1.0.0',
      dsl: `ruleId: NEW.${ruleset.code}.V1\nversion: 1.0.0\nlayer: ${ruleset.layer}\nscope:\n  subjectType: PERSON\n  domain: ${ruleset.domain ?? 'D2'}\nqualityGate:\n  completenessGte: 0.95\ninputs: []\ndecision:\n  - otherwise:\n      color: GREEN\n      classification: NORMAL\n`,
      change_reason: '',
    });
    setEditError(null);
    setEditOpen(true);
  }

  // 打开编辑版本 Modal
  async function openEditVersion(version: RuleVersion) {
    setEditMode('update');
    setEditError(null);
    setEditForm({
      ruleset_id: version.ruleset_id,
      version_id: version.id,
      version: version.version,
      dsl: version.dsl,
      change_reason: '',
    });
    setEditOpen(true);
  }

  // 提交编辑/新建
  async function submitEdit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setEditLoading(true);
    setEditError(null);
    try {
      if (editMode === 'create') {
        await api.rules.createVersion(editForm.ruleset_id, {
          version: editForm.version,
          dsl: editForm.dsl,
          change_reason: editForm.change_reason || undefined,
        });
      } else {
        await api.rules.updateVersion(editForm.version_id, {
          version: editForm.version,
          dsl: editForm.dsl,
          change_reason: editForm.change_reason || undefined,
        });
      }
      setEditOpen(false);
      // 重新加载：刷新展开的版本列表
      if (expandedId) {
        const vers = await api.rules.get(expandedId);
        setVersions(vers);
      }
    } catch (err) {
      setEditError(err instanceof Error ? err.message : '操作失败');
    } finally {
      setEditLoading(false);
    }
  }

  // 发布版本
  async function handlePublish(version: RuleVersion) {
    const key = `publish:${version.id}`;
    if (actionLoading[key]) return;
    setActionLoading((m) => ({ ...m, [key]: true }));
    try {
      await api.rules.publishVersion(version.id);
      // 重新加载版本列表
      if (expandedId) {
        const vers = await api.rules.get(expandedId);
        setVersions(vers);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : '发布失败');
    } finally {
      setActionLoading((m) => ({ ...m, [key]: false }));
    }
  }

  // 下线版本
  async function handleRetire(version: RuleVersion) {
    if (!window.confirm(`确定要下线规则版本 ${version.id} 吗？`)) return;
    const key = `retire:${version.id}`;
    if (actionLoading[key]) return;
    setActionLoading((m) => ({ ...m, [key]: true }));
    try {
      await api.rules.retireVersion(version.id);
      if (expandedId) {
        const vers = await api.rules.get(expandedId);
        setVersions(vers);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : '下线失败');
    } finally {
      setActionLoading((m) => ({ ...m, [key]: false }));
    }
  }

  // 删除版本
  async function handleDelete(version: RuleVersion) {
    if (!window.confirm(`确定要删除规则版本 ${version.id} 吗？此操作不可恢复。`)) return;
    const key = `delete:${version.id}`;
    if (actionLoading[key]) return;
    setActionLoading((m) => ({ ...m, [key]: true }));
    try {
      await api.rules.deleteVersion(version.id);
      if (expandedId) {
        const vers = await api.rules.get(expandedId);
        setVersions(vers);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : '删除失败');
    } finally {
      setActionLoading((m) => ({ ...m, [key]: false }));
    }
  }

  return (
    <div className="space-y-4">
      {/* 标题 */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-slate-800">
            规则
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            规则列表 · 治理中心 CRUD
          </p>
        </div>
        <div className="flex items-center gap-2">
          <RuleAdvisorButton
            onApply={(draft) => {
              // AI 草稿已生成，提示用户去新建版本时粘贴
              setError(`AI 规则草稿已生成（${(draft as { rules?: unknown[] }).rules?.length ?? 0} 条规则），请新建版本时将 YAML 粘贴到 DSL 编辑器`);
            }}
          />
          <PermissionGate perm="rule:create">
            <button
              type="button"
              onClick={() => {
                const first = rulesets[0];
                if (first) void openCreateVersion(first);
              }}
              disabled={rulesets.length === 0}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm text-white bg-blue-600 hover:bg-blue-700 disabled:bg-slate-300 rounded-md transition"
            >
              <Plus className="h-4 w-4" />
              新建规则版本
            </button>
          </PermissionGate>
          <PermissionGate perm="rule:simulate">
            <button
              type="button"
              onClick={() => {
                const first = rulesets[0];
                if (first) void openSimulate(first);
              }}
              disabled={rulesets.length === 0}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm text-white bg-slate-600 hover:bg-slate-700 disabled:bg-slate-300 rounded-md transition"
            >
              <Play className="h-4 w-4" />
              模拟运行
            </button>
          </PermissionGate>
        </div>
      </div>

      {/* 层级标签页 */}
      <div className="flex items-center gap-1 border-b border-slate-200">
        {LAYERS.map((l) => {
          const active = activeLayer === l.key;
          return (
            <button
              key={l.key}
              type="button"
              onClick={() => setActiveLayer(l.key)}
              className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px transition ${
                active
                  ? 'text-blue-600 border-blue-500'
                  : 'text-slate-500 border-transparent hover:text-slate-700'
              }`}
            >
              {l.label}
            </button>
          );
        })}
      </div>

      {/* 错误提示 */}
      {error && (
        <div className="px-4 py-3 bg-red-50 border border-red-200 rounded-md text-sm text-red-700">
          {error}
        </div>
      )}

      {/* 规则集表格 */}
      {loading ? (
        <Skeleton variant="card" height={320} />
      ) : (
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-white rounded-lg border border-slate-200 shadow-sm overflow-hidden"
        >
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200">
              <thead className="bg-slate-50">
                <tr>
                  <Th className="w-10" />
                  <Th>编码</Th>
                  <Th>名称</Th>
                  <Th>域</Th>
                  <Th>层级</Th>
                  <Th>描述</Th>
                  <Th className="text-right">操作</Th>
                </tr>
              </thead>
              <tbody className="bg-white divide-y divide-slate-100">
                {rulesets.length === 0 ? (
                  <tr>
                    <td
                      colSpan={7}
                      className="px-4 py-8 text-center text-sm text-slate-400"
                    >
                      暂无数据
                    </td>
                  </tr>
                ) : (
                  rulesets.map((r) => {
                    const expanded = expandedId === r.id;
                    return (
                      <Fragment key={r.id}>
                        <tr className="hover:bg-slate-50">
                          <Td>
                            <button
                              type="button"
                              onClick={() => toggleExpand(r)}
                              className="text-slate-400 hover:text-slate-600"
                            >
                              {expanded ? (
                                <ChevronDown className="h-4 w-4" />
                              ) : (
                                <ChevronRight className="h-4 w-4" />
                              )}
                            </button>
                          </Td>
                          <Td>
                            <span className="font-mono text-xs text-slate-700">
                              {r.code}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-sm font-medium text-slate-800">
                              {r.name}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs text-slate-600">
                              {r.domain ?? '—'}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs px-2 py-0.5 bg-slate-100 text-slate-600 rounded">
                              {r.layer}
                            </span>
                          </Td>
                          <Td>
                            <span className="text-xs text-slate-500 line-clamp-1">
                              {r.description ?? '—'}
                            </span>
                          </Td>
                          <Td>
                            <div className="flex items-center justify-end gap-2">
                              <PermissionGate perm="rule:create">
                                <button
                                  type="button"
                                  onClick={() => openCreateVersion(r)}
                                  className="inline-flex items-center gap-1 text-xs text-blue-600 hover:text-blue-700 transition"
                                >
                                  <Plus className="h-3.5 w-3.5" />
                                  新建版本
                                </button>
                              </PermissionGate>
                              <PermissionGate perm="rule:simulate">
                                <button
                                  type="button"
                                  onClick={() => openSimulate(r)}
                                  className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-700 transition"
                                >
                                  <Play className="h-3.5 w-3.5" />
                                  模拟
                                </button>
                              </PermissionGate>
                            </div>
                          </Td>
                        </tr>
                        {expanded && (
                          <tr className="bg-slate-50/50">
                            <td />
                            <td colSpan={6} className="px-4 py-3">
                              {versionsLoading ? (
                                <Skeleton variant="text" lines={2} />
                              ) : versions.length === 0 ? (
                                <div className="text-xs text-slate-400 py-2">
                                  暂无数据
                                </div>
                              ) : (
                                <div className="space-y-2">
                                  <div className="text-xs font-medium text-slate-600 mb-1">
                                    版本 · {versions.length}
                                  </div>
                                  {versions.map((v) => {
                                    const parsed = parsedMap[v.id];
                                    const isLoadingParsed = parsedLoadingMap[v.id];
                                    return (
                                      <div
                                        key={v.id}
                                        className="p-3 bg-white border border-slate-200 rounded-md space-y-2"
                                      >
                                        {/* 标题栏 */}
                                        <div className="flex items-start gap-3">
                                          <span className="text-xs font-mono text-slate-700 mt-0.5 shrink-0">
                                            v{v.version}
                                          </span>
                                          <span
                                            className={`text-xs px-2 py-0.5 border rounded-full shrink-0 ${statusBadgeClass(
                                              v.approval_status
                                            )}`}
                                          >
                                            {v.approval_status}
                                          </span>
                                          {parsed && (
                                            <span className="text-xs font-medium text-slate-700 truncate">
                                              {parsed.rule_id}
                                            </span>
                                          )}
                                          <div className="ml-auto flex items-center gap-2 shrink-0">
                                            {/* 视图切换 */}
                                            <div className="flex items-center border border-slate-200 rounded-md text-xs overflow-hidden">
                                              <button
                                                type="button"
                                                onClick={() => setViewMode('structured')}
                                                className={`px-2 py-1 inline-flex items-center gap-1 ${
                                                  viewMode === 'structured'
                                                    ? 'bg-blue-50 text-blue-700'
                                                    : 'bg-white text-slate-500 hover:text-slate-700'
                                                }`}
                                                title="结构化决策表视图"
                                              >
                                                <LayoutList className="h-3 w-3" />
                                                结构化
                                              </button>
                                              <button
                                                type="button"
                                                onClick={() => setViewMode('raw')}
                                                className={`px-2 py-1 inline-flex items-center gap-1 ${
                                                  viewMode === 'raw'
                                                    ? 'bg-blue-50 text-blue-700'
                                                    : 'bg-white text-slate-500 hover:text-slate-700'
                                                }`}
                                                title="原始 YAML/DSL"
                                              >
                                                <FileCode className="h-3 w-3" />
                                                原始
                                              </button>
                                            </div>
                                            <PermissionGate perm="rule:simulate">
                                              <button
                                                type="button"
                                                onClick={() => openSimulate(r, v)}
                                                className="inline-flex items-center gap-1 text-xs text-blue-600 hover:text-blue-700 transition"
                                              >
                                                <Play className="h-3 w-3" />
                                                模拟
                                              </button>
                                            </PermissionGate>
                                            {/* B3 阶段：版本 CRUD 按钮 */}
                                            <PermissionGate perm="rule:create">
                                              {v.approval_status === 'DRAFT' && (
                                                <>
                                                  <button
                                                    type="button"
                                                    onClick={() => openEditVersion(v)}
                                                    className="inline-flex items-center gap-1 text-xs text-amber-600 hover:text-amber-700 transition"
                                                    title="编辑规则（仅 DRAFT 状态）"
                                                  >
                                                    <Edit3 className="h-3 w-3" />
                                                    编辑
                                                  </button>
                                                  <button
                                                    type="button"
                                                    onClick={() => handlePublish(v)}
                                                    disabled={actionLoading[`publish:${v.id}`]}
                                                    className="inline-flex items-center gap-1 text-xs text-emerald-600 hover:text-emerald-700 disabled:text-slate-300 transition"
                                                    title="发布规则（DRAFT → APPROVED）"
                                                  >
                                                    <CheckCircle2 className="h-3 w-3" />
                                                    发布
                                                  </button>
                                                  <button
                                                    type="button"
                                                    onClick={() => handleDelete(v)}
                                                    disabled={actionLoading[`delete:${v.id}`]}
                                                    className="inline-flex items-center gap-1 text-xs text-rose-600 hover:text-rose-700 disabled:text-slate-300 transition"
                                                    title="删除规则（仅 DRAFT 状态）"
                                                  >
                                                    <Trash2 className="h-3 w-3" />
                                                    删除
                                                  </button>
                                                </>
                                              )}
                                              {v.approval_status === 'APPROVED' && (
                                                <button
                                                  type="button"
                                                  onClick={() => handleRetire(v)}
                                                  disabled={actionLoading[`retire:${v.id}`]}
                                                  className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-700 disabled:text-slate-300 transition"
                                                  title="下线规则（APPROVED → RETIRED）"
                                                >
                                                  <PowerOff className="h-3 w-3" />
                                                  下线
                                                </button>
                                              )}
                                            </PermissionGate>
                                          </div>
                                        </div>

                                        {/* 视图内容 */}
                                        {viewMode === 'structured' ? (
                                          isLoadingParsed ? (
                                            <Skeleton variant="text" lines={4} />
                                          ) : parsed ? (
                                            <StructuredRuleView parsed={parsed} />
                                          ) : (
                                            <div className="text-xs text-slate-400 italic px-2 py-1">
                                              解析失败，请切换到「原始」视图
                                            </div>
                                          )
                                        ) : (
                                          <pre className="text-xs text-slate-600 font-mono bg-slate-50 p-2 rounded overflow-x-auto max-h-48">
                                            {v.dsl}
                                          </pre>
                                        )}

                                        {/* 生效时间 */}
                                        <div className="text-xs text-slate-400 flex gap-4 pt-1 border-t border-slate-100">
                                          <span>生效: {v.effective_from ?? '—'}</span>
                                          <span>失效: {v.effective_to ?? '—'}</span>
                                        </div>
                                      </div>
                                    );
                                  })}
                                </div>
                              )}
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </motion.div>
      )}

      {/* 模拟运行 Modal */}
      {simOpen && (
        <Modal
          title="模拟运行"
          onClose={() => setSimOpen(false)}
        >
          <form onSubmit={submitSimulate} className="space-y-4">
            <Field label="规则版本 ID">
              <input
                type="text"
                value={simForm.version_id}
                onChange={(e) =>
                  setSimForm((f) => ({ ...f, version_id: e.target.value }))
                }
                className={INPUT_CLS}
                placeholder="留空则使用规则集最新版本"
              />
            </Field>
            <Field label="测试数据 (JSON)" required>
              <textarea
                rows={6}
                required
                value={simForm.test_data}
                onChange={(e) =>
                  setSimForm((f) => ({ ...f, test_data: e.target.value }))
                }
                className={`${INPUT_CLS} font-mono text-xs`}
              />
            </Field>
            {simOutput && (
              <div>
                <div className="text-xs font-medium text-slate-600 mb-1">
                  输出结果
                </div>
                <pre className="text-xs text-slate-700 bg-slate-50 border border-slate-200 rounded-md p-3 max-h-48 overflow-auto whitespace-pre-wrap">
                  {simOutput}
                </pre>
              </div>
            )}
            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setSimOpen(false)}
                className="px-3 py-1.5 text-sm text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 transition"
              >
                取消
              </button>
              <button
                type="submit"
                disabled={simLoading}
                className="px-3 py-1.5 text-sm text-white bg-blue-600 hover:bg-blue-700 disabled:bg-slate-300 rounded-md transition"
              >
                {simLoading ? '加载中' : '运行'}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* B3 阶段：新建/编辑规则版本 Modal */}
      {editOpen && (
        <Modal
          title={editMode === 'create' ? '新建规则版本' : '编辑规则版本'}
          onClose={() => !editLoading && setEditOpen(false)}
        >
          <form onSubmit={submitEdit} className="space-y-4">
            <Field label="规则集" required>
              <input
                type="text"
                value={editForm.ruleset_id}
                disabled
                className={`${INPUT_CLS} bg-slate-50 text-slate-500`}
              />
            </Field>
            <Field label="版本号" required>
              <input
                type="text"
                required
                value={editForm.version}
                onChange={(e) =>
                  setEditForm((f) => ({ ...f, version: e.target.value }))
                }
                className={INPUT_CLS}
                placeholder="例如 4.20.0"
              />
            </Field>
            <Field label="DSL（YAML）" required>
              <textarea
                rows={14}
                required
                value={editForm.dsl}
                onChange={(e) =>
                  setEditForm((f) => ({ ...f, dsl: e.target.value }))
                }
                className={`${INPUT_CLS} font-mono text-xs`}
                placeholder="ruleId: ...&#10;version: ...&#10;scope: { subjectType: PERSON, domain: D2 }&#10;qualityGate: { completenessGte: 0.95 }&#10;inputs: [...]&#10;decision: [...]"
              />
            </Field>
            <Field label="变更说明">
              <input
                type="text"
                value={editForm.change_reason}
                onChange={(e) =>
                  setEditForm((f) => ({ ...f, change_reason: e.target.value }))
                }
                className={INPUT_CLS}
                placeholder="例如：调高费率阈值"
              />
            </Field>
            {editError && (
              <div className="px-3 py-2 bg-rose-50 border border-rose-200 rounded text-xs text-rose-700">
                {editError}
              </div>
            )}
            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditOpen(false)}
                disabled={editLoading}
                className="px-3 py-1.5 text-sm text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 disabled:opacity-50 transition"
              >
                取消
              </button>
              <button
                type="submit"
                disabled={editLoading}
                className="px-3 py-1.5 text-sm text-white bg-blue-600 hover:bg-blue-700 disabled:bg-slate-300 rounded-md transition"
              >
                {editLoading ? '保存中' : editMode === 'create' ? '创建' : '保存'}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}

// ===== 通用小组件 =====

const INPUT_CLS =
  'w-full px-3 py-2 text-sm border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent';

// ===== 结构化规则视图（v4.20+ 友好展示）=====

function StructuredRuleView({ parsed }: { parsed: ParsedRule }) {
  return (
    <div className="space-y-3 px-1">
      {/* 解析错误提示 */}
      {parsed.parse_error && (
        <div className="flex items-center gap-2 px-3 py-2 bg-rose-50 border border-rose-200 rounded text-xs text-rose-700">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" />
          YAML 解析失败：{parsed.parse_error}
        </div>
      )}

      {/* 元信息 */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-xs">
        {parsed.layer && (
          <MetaCell label="层级" value={parsed.layer} />
        )}
        {parsed.scope?.subjectType && (
          <MetaCell label="对象类型" value={parsed.scope.subjectType} />
        )}
        {parsed.scope?.domain && (
          <MetaCell
            label="域"
            value={[parsed.scope.domain, parsed.scope.subDomain].filter(Boolean).join(' / ')}
          />
        )}
        {parsed.quality_gate?.completenessGte !== undefined && (
          <MetaCell
            label="质量门禁"
            value={`完整度 ≥ ${(parsed.quality_gate.completenessGte * 100).toFixed(0)}%`}
          />
        )}
        {parsed.effective_period?.from && (
          <MetaCell label="生效时间" value={parsed.effective_period.from} />
        )}
      </div>

      {/* 输入参数 */}
      {parsed.inputs && parsed.inputs.length > 0 && (
        <div>
          <div className="text-xs font-medium text-slate-600 mb-1">输入参数</div>
          <div className="flex flex-wrap gap-1">
            {parsed.inputs.map((inp) => (
              <span
                key={inp}
                className="text-2xs font-mono px-1.5 py-0.5 bg-slate-100 text-slate-700 rounded"
              >
                {inp}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* 决策表 */}
      {parsed.decision && parsed.decision.length > 0 && (
        <div>
          <div className="text-xs font-medium text-slate-600 mb-1">
            决策表 · {parsed.decision.length} 条
          </div>
          <div className="border border-slate-200 rounded-md overflow-hidden">
            <table className="w-full text-xs">
              <thead className="bg-slate-50">
                <tr>
                  <th className="text-left px-2 py-1.5 font-medium text-slate-600 w-1/2">
                    条件
                  </th>
                  <th className="text-left px-2 py-1.5 font-medium text-slate-600">
                    输出
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {parsed.decision.map((d, idx) => {
                  const out = d.output || {};
                  const color = out.color as string | undefined;
                  const classification = out.classification as string | undefined;
                  const responseLevel = out.responseLevel as string | undefined;
                  const action = out.action as string | undefined;
                  const hardSignal = out.hardSignal as string | undefined;
                  // 子规则（PERF_GROUP/FEE_GROUP）输出字段不同
                  const isSubRule =
                    (out.perfGroup !== undefined || out.feeGroup !== undefined) &&
                    !color;
                  return (
                    <tr key={idx} className="hover:bg-slate-50/50">
                      <td className="px-2 py-2 align-top">
                        <code className="text-2xs font-mono text-slate-700 break-all">
                          {d.when !== undefined
                            ? `when ${d.when}`
                            : d.otherwise !== undefined
                              ? 'otherwise (默认分支)'
                              : '(未知条件)'}
                        </code>
                        {hardSignal && (
                          <div className="text-2xs text-rose-600 mt-1">
                            ⚠ 硬信号：{hardSignal}
                          </div>
                        )}
                      </td>
                      <td className="px-2 py-2 align-top">
                        {isSubRule ? (
                          (() => {
                            const perfGroup =
                              typeof out.perfGroup === 'string' ? out.perfGroup : null;
                            const feeGroup =
                              typeof out.feeGroup === 'string' ? out.feeGroup : null;
                            return (
                              <div className="flex flex-wrap items-center gap-1.5">
                                {perfGroup && <GroupBadge group={perfGroup} type="perf" />}
                                {feeGroup && <GroupBadge group={feeGroup} type="fee" />}
                                {out.baseScore !== undefined && out.baseScore !== null && (
                                  <span className="text-2xs px-1.5 py-0.5 bg-slate-100 text-slate-700 rounded">
                                    基础分 {String(out.baseScore)}
                                  </span>
                                )}
                                {typeof out.reason === 'string' && out.reason && (
                                  <span className="text-2xs text-slate-500">
                                    {out.reason}
                                  </span>
                                )}
                              </div>
                            );
                          })()
                        ) : (
                          <div className="flex flex-wrap items-center gap-1.5">
                            {color && (
                              <span
                                className={`text-2xs px-1.5 py-0.5 border rounded font-medium ${COLOR_BADGE[color] || 'bg-slate-100 text-slate-600'}`}
                              >
                                {color}
                              </span>
                            )}
                            {classification && (
                              <span className="text-2xs px-1.5 py-0.5 bg-slate-100 text-slate-700 rounded">
                                {classification}
                              </span>
                            )}
                            {responseLevel && (
                              <span
                                className={`text-2xs px-1.5 py-0.5 border rounded font-medium ${RESPONSE_BADGE[responseLevel] || 'bg-slate-100 text-slate-600'}`}
                              >
                                {responseLevel}
                              </span>
                            )}
                            {action && (
                              <span className="text-2xs text-slate-500">
                                → {action}
                              </span>
                            )}
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 证据模板 */}
      {parsed.evidence_template && (
        <div>
          <div className="text-xs font-medium text-slate-600 mb-1">证据模板</div>
          <div className="text-2xs font-mono text-slate-700 bg-slate-50 border border-slate-200 rounded px-2 py-1.5 break-all">
            {parsed.evidence_template}
          </div>
        </div>
      )}

      {/* 子规则 */}
      {parsed.sub_rules && parsed.sub_rules.length > 0 && (
        <div>
          <div className="text-xs font-medium text-slate-600 mb-1">
            子规则 · {parsed.sub_rules.length} 条
          </div>
          <div className="flex flex-wrap gap-1.5">
            {parsed.sub_rules.map((sr) => (
              <span
                key={sr.rule_id}
                className="text-2xs px-2 py-1 bg-indigo-50 text-indigo-700 border border-indigo-200 rounded"
                title={sr.description}
              >
                {sr.rule_id} <span className="text-indigo-400">v{sr.version}</span>
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function MetaCell({ label, value }: { label: string; value: string }) {
  return (
    <div className="px-2 py-1.5 bg-slate-50 border border-slate-200 rounded">
      <div className="text-2xs text-slate-500">{label}</div>
      <div className="text-xs font-medium text-slate-800 truncate">{value}</div>
    </div>
  );
}

function GroupBadge({
  group,
  type,
}: {
  group: string;
  type: 'perf' | 'fee';
}) {
  const colorCls = COLOR_BADGE[group] || 'bg-slate-100 text-slate-600';
  const label = type === 'perf' ? '业绩' : '费用';
  return (
    <span
      className={`text-2xs px-1.5 py-0.5 border rounded font-medium ${colorCls}`}
    >
      {label} {group}
    </span>
  );
}

function Th({
  children,
  className = '',
}: {
  children?: ReactNode;
  className?: string;
}) {
  return (
    <th
      scope="col"
      className={`px-4 py-3 text-left text-xs font-medium text-slate-500 uppercase tracking-wider ${className}`}
    >
      {children}
    </th>
  );
}

function Td({
  children,
  className = '',
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <td className={`px-4 py-3 text-sm text-slate-700 ${className}`}>{children}</td>
  );
}

function Field({
  label,
  required,
  children,
}: {
  label: string;
  required?: boolean;
  children: ReactNode;
}) {
  return (
    <div>
      <label className="block text-xs font-medium text-slate-600 mb-1">
        {label}
        {required && <span className="text-red-500 ml-0.5">*</span>}
      </label>
      {children}
    </div>
  );
}

