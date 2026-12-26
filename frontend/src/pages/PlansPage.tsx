import { Modal } from '@/components/Modal';
// 改进计划 - 我提交 / 待我审批 / 全部历史
// 业务说明：改进计划是"诊断→响应→执行→次月验证"PDCA 闭环的核心节点。
// 诊断卡发布后，代表基于红黄黑灯诊断结果，提交 SMART 改进计划；
// 经理审批 → 代表执行 → 月度 checkpoint → 次月复核 → 闭环率进入 PDCA 报告。
//
// 3 Tab 业务视图（K-2 闭环 + K-6 治理）：
//   我提交的  - 我（代表/经理）作为 owner 的所有计划
//   待我审批  - approval_status='PENDING' 且我有 plan:approve 权限
//   全部历史  - 治理角色可看所有 plan
import { useEffect, useState, useCallback } from 'react';
import {
  TrendingUp, AlertCircle, Loader2, ChevronRight, User, Building2, Tag,
  Clock, XCircle, ListFilter, History, FileText,
  Inbox, Target, Calendar, Award, Activity, Plus, CheckCircle2,
} from 'lucide-react';
import { api } from '@/services/api';
import { useAuthStore } from '@/store/authStore';
import type { DiagnosticCase } from '@/types';

type TabKey = 'mine' | 'pending' | 'all';

interface SmartItem { key: string; value: string; }
interface PlanItem {
  id: string;
  case_id: string;
  owner: string;
  smart_items: SmartItem[] | string;
  due_at: string;
  approval_status: string;
  approved_by: string | null;
  approved_at: string | null;
  status: string;
  created_at: string;
  subject_id?: string;
  case_status?: string;
  period?: string;
  // P2 §4.7 PDCA 阶段验收字段
  checkpoint_at?: string | null;
  attainment_rate?: number | null;
  signal_cleared?: number | null;
}

interface PlanAction {
  id: string;
  plan_id: string;
  target_metric: string | null;
  baseline: number | null;
  target: number | null;
  actual: number | null;
  checkpoint_at: string | null;
  note: string | null;
}

interface PlanDetail extends PlanItem {
  actions: PlanAction[];
  case: DiagnosticCase & { period?: string };
  // P2 §4.7 PDCA 阶段验收（PlanDetail 通过 SELECT * 自动带回）
  checkpoint_at?: string | null;
  attainment_rate?: number | null;
  signal_cleared?: number | null;
}

const TABS: Array<{ key: TabKey; label: string; icon: typeof Inbox }> = [
  { key: 'mine', label: '我提交的', icon: FileText },
  { key: 'pending', label: '待我审批', icon: Inbox },
  { key: 'all', label: '全部历史', icon: History },
];

const STATUS_BADGE: Record<string, { label: string; cls: string }> = {
  PENDING: { label: '待审批', cls: 'bg-amber-50 text-amber-700 border-amber-200' },
  APPROVED: { label: '已批准', cls: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  REJECTED: { label: '已驳回', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  IN_PROGRESS: { label: '执行中', cls: 'bg-blue-50 text-blue-700 border-blue-200' },
  CLOSED: { label: '已闭环', cls: 'bg-slate-100 text-slate-700 border-slate-200' },
  PARTIAL: { label: '部分达成', cls: 'bg-indigo-50 text-indigo-700 border-indigo-200' },
  UNRESOLVED: { label: '未解决', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  DRAFT: { label: '草稿', cls: 'bg-slate-50 text-slate-600 border-slate-200' },
};

const SMART_LETTER: Record<string, string> = {
  S: '具体', M: '可衡量', A: '可达成', R: '相关', T: '时限',
};

const SMART_COLOR: Record<string, string> = {
  S: 'bg-blue-100 text-blue-700 border-blue-200',
  M: 'bg-emerald-100 text-emerald-700 border-emerald-200',
  A: 'bg-amber-100 text-amber-700 border-amber-200',
  R: 'bg-purple-100 text-purple-700 border-purple-200',
  T: 'bg-rose-100 text-rose-700 border-rose-200',
};

export default function PlansPage() {
  const user = useAuthStore((s) => s.user);

  const [tab, setTab] = useState<TabKey>('mine');
  const [items, setItems] = useState<PlanItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<PlanDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [tabCounts, setTabCounts] = useState<Record<TabKey, number>>({
    mine: 0, pending: 0, all: 0,
  });
  const [showCreate, setShowCreate] = useState(false);

  // 加载列表
  const fetchList = useCallback(async (tabKey: TabKey) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.cases.plans.list({ tab: tabKey, page: 1, size: 50 });
      setItems(res.items);
      setTotal(res.total);
      setTabCounts((prev) => ({ ...prev, [tabKey]: res.total }));
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败');
      setItems([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  }, []);

  // 加载详情
  const fetchDetail = useCallback(async (id: string) => {
    setDetailLoading(true);
    try {
      const d = await api.cases.plans.detail(id);
      setDetail(d);
    } catch (e) {
      setDetail(null);
      console.error('加载详情失败', e);
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchList(tab);
    setSelectedId(null);
    setDetail(null);
  }, [tab, fetchList]);

  useEffect(() => {
    if (selectedId) {
      fetchDetail(selectedId);
    } else {
      setDetail(null);
    }
  }, [selectedId, fetchDetail]);

  return (
    <div className="space-y-4">
      {/* 页头 */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900 flex items-center gap-2">
            <TrendingUp className="h-6 w-6 text-blue-600" />
            我的改进计划
          </h1>
          <p className="text-sm text-slate-500 mt-1">提交 SMART 改进计划并跟踪审批</p>
        </div>
        <div className="flex items-center gap-3">
          <div className="text-xs text-slate-500">
            当前用户：<span className="font-medium text-slate-700">{user?.user_id || '-'}</span>
          </div>
          <button
            onClick={() => setShowCreate(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-blue-600 text-white text-sm font-medium hover:bg-blue-700 transition"
          >
            <Plus className="h-4 w-4" />
            新建 SMART 计划
          </button>
        </div>
      </div>

      {/* 通俗说明卡（K-6 · 治理透明） */}
      <div className="rounded-lg border border-blue-200 bg-blue-50/50 p-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-sm">
          <div>
            <div className="text-2xs text-slate-500 uppercase tracking-wide">谁用</div>
            <div className="text-sm text-slate-800 mt-0.5">代表（提交）/ 地区经理/区域经理（审批/打回）/ 治理角色（审计）</div>
          </div>
          <div>
            <div className="text-2xs text-slate-500 uppercase tracking-wide">什么时候用</div>
            <div className="text-sm text-slate-800 mt-0.5">诊断卡发布后，对红黄黑灯问题提交 SMART 5 项改进计划；经理 7 天内审批</div>
          </div>
          <div>
            <div className="text-2xs text-slate-500 uppercase tracking-wide">决定什么</div>
            <div className="text-sm text-slate-800 mt-0.5">SMART 计划 → 经理审批 → 执行 checkpoint → 次月复核 → 闭环率入 PDCA 报告</div>
          </div>
        </div>
      </div>

      {/* Tab */}
      <div className="border-b border-slate-200">
        <nav className="-mb-px flex gap-6" aria-label="Tabs">
          {TABS.map((tt) => {
            const Icon = tt.icon;
            const isActive = tab === tt.key;
            return (
              <button
                key={tt.key}
                onClick={() => setTab(tt.key)}
                className={`group inline-flex items-center gap-2 py-3 px-1 border-b-2 text-sm font-medium transition ${
                  isActive
                    ? 'border-blue-500 text-blue-600'
                    : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
                }`}
              >
                <Icon className="h-4 w-4" />
                {tt.label}
                {tabCounts[tt.key] > 0 && (
                  <span className={`ml-1 px-1.5 py-0.5 text-2xs rounded-full ${
                    isActive ? 'bg-blue-100 text-blue-700' : 'bg-slate-100 text-slate-600'
                  }`}>
                    {tabCounts[tt.key]}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>

      {/* 主内容区：左列表 + 右详情 */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        {/* 左：列表 */}
        <div className="lg:col-span-2 space-y-2">
          {loading ? (
            <div className="rounded-lg border border-slate-200 bg-white p-8 flex items-center justify-center gap-2 text-sm text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin" />
              加载中…
            </div>
          ) : error ? (
            <div className="rounded-lg border border-rose-200 bg-rose-50/50 p-4 flex items-start gap-2 text-sm text-rose-700">
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
              {error}
            </div>
          ) : items.length === 0 ? (
            <div className="rounded-lg border border-slate-200 bg-white p-8 text-center">
              <ListFilter className="h-8 w-8 text-slate-300 mx-auto mb-2" />
              <div className="text-sm text-slate-500">
                {tab === 'mine' && '你还没有提交过改进计划'}
                {tab === 'pending' && '当前没有待你审批的计划'}
                {tab === 'all' && '暂无任何改进计划'}
              </div>
            </div>
          ) : (
            items.map((p) => {
              const badge = STATUS_BADGE[p.approval_status] || STATUS_BADGE.DRAFT;
              const smartItems = typeof p.smart_items === 'string'
                ? safeParse(p.smart_items, []) as SmartItem[]
                : p.smart_items;
              const firstSmart = smartItems?.[0]?.value || '（未填写 SMART）';
              const isSelected = selectedId === p.id;
              return (
                <button
                  key={p.id}
                  onClick={() => setSelectedId(p.id)}
                  className={`w-full text-left rounded-lg border p-3 transition ${
                    isSelected
                      ? 'border-blue-300 bg-blue-50/40 shadow-sm'
                      : 'border-slate-200 bg-white hover:border-slate-300 hover:shadow-sm'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 text-sm">
                        <User className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                        <span className="font-medium text-slate-800 truncate">{p.owner}</span>
                        <span className="text-2xs text-slate-400">·</span>
                        <Building2 className="h-3 w-3 text-slate-400" />
                        <span className="text-xs text-slate-500 truncate">{p.subject_id || '-'}</span>
                      </div>
                      <div className="text-xs text-slate-500 mt-0.5 truncate flex items-center gap-1.5">
                        <Target className="h-3 w-3 shrink-0" />
                        {p.period || '-'} · {firstSmart}
                      </div>
                      <div className="flex items-center gap-2 mt-1.5 text-2xs text-slate-500">
                        <Calendar className="h-3 w-3" />
                        截止 {p.due_at?.slice(0, 10) || '-'}
                      </div>
                    </div>
                    <span className={`shrink-0 text-2xs px-1.5 py-0.5 rounded border ${badge.cls}`}>
                      {badge.label}
                    </span>
                  </div>
                  <div className="flex items-center justify-between mt-2 text-2xs text-slate-400">
                    <span className="flex items-center gap-1">
                      <Clock className="h-3 w-3" />
                      {p.created_at?.slice(0, 16) || '-'}
                    </span>
                    {isSelected ? (
                      <ChevronRight className="h-3 w-3 rotate-180" />
                    ) : (
                      <ChevronRight className="h-3 w-3" />
                    )}
                  </div>
                </button>
              );
            })
          )}
        </div>

        {/* 右：详情面板 */}
        <div className="lg:col-span-3">
          <div className="rounded-lg border border-slate-200 bg-white min-h-[400px]">
            {selectedId ? (
              detailLoading ? (
                <div className="p-8 flex items-center justify-center gap-2 text-sm text-slate-500">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  加载详情…
                </div>
              ) : detail ? (
                <PlanDetailView detail={detail} onRefreshDetail={() => fetchDetail(selectedId)} />
              ) : (
                <div className="p-8 text-center text-sm text-rose-600">详情加载失败</div>
              )
            ) : (
              <div className="p-8 text-center">
                <FileText className="h-10 w-10 text-slate-200 mx-auto mb-2" />
                <div className="text-sm text-slate-500">从左侧选择一条计划查看详情</div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* 底部统计 */}
      <div className="text-2xs text-slate-400 text-right">
        共 {total} 条 · 当前 Tab：{TABS.find((tt) => tt.key === tab)?.label}
      </div>

      {/* SMART 新建模态框 */}
      {showCreate && (
        <CreatePlanModal
          onClose={() => setShowCreate(false)}
          onCreated={() => {
            setShowCreate(false);
            fetchList(tab);
          }}
        />
      )}
    </div>
  );
}

// ============================================================
// 详情面板子组件
// ============================================================
function PlanDetailView({ detail, onRefreshDetail }: { detail: PlanDetail; onRefreshDetail?: () => void }) {
  const badge = STATUS_BADGE[detail.approval_status] || STATUS_BADGE.DRAFT;
  const smartItems = typeof detail.smart_items === 'string'
    ? safeParse(detail.smart_items, []) as SmartItem[]
    : detail.smart_items;
  const caseSubject = (detail.case as { subject_id?: string } | undefined)?.subject_id;

  return (
    <div className="space-y-4">
      {/* 头部 */}
      <div className="flex items-start justify-between">
        <div>
          <div className="flex items-center gap-2 text-base font-semibold text-slate-800">
            <Tag className="h-4 w-4 text-blue-500" />
            改进计划 {detail.id}
            <span className={`text-2xs px-1.5 py-0.5 rounded border ${badge.cls}`}>
              {badge.label}
            </span>
          </div>
          <div className="text-xs text-slate-500 mt-1">
            关联诊断卡：<span className="font-mono">{detail.case_id}</span> · 周期 {detail.period || '-'}
          </div>
        </div>
      </div>

      {/* 诊断卡摘要 */}
      <section>
        <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">
          关联诊断卡
        </h3>
        <div className="rounded-md border border-slate-200 bg-slate-50/50 p-3 space-y-1.5 text-sm">
          <Row icon={User} label="对象" value={caseSubject || detail.subject_id || '-'} />
          <Row icon={Calendar} label="截止时间" value={detail.due_at?.slice(0, 10) || '-'} />
          <Row icon={Award} label="审批人" value={
            detail.approved_by
              ? `${detail.approved_by} (${detail.approved_at?.slice(0, 10) || '-'})`
              : '尚未审批'
          } />
        </div>
      </section>

      {/* SMART 5 项 */}
      <section>
        <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2 flex items-center gap-1.5">
          <Target className="h-3.5 w-3.5" />
          SMART 5 项
        </h3>
        <div className="space-y-2">
          {smartItems && smartItems.length > 0 ? (
            smartItems.map((s, idx) => (
              <div key={idx} className="rounded-md border border-slate-200 bg-white p-2.5 flex items-start gap-2">
                <span className={`shrink-0 inline-flex items-center justify-center h-6 w-6 rounded-full text-xs font-semibold border ${SMART_COLOR[s.key] || 'bg-slate-100 text-slate-700 border-slate-200'}`}>
                  {s.key}
                </span>
                <div className="flex-1 min-w-0">
                  <div className="text-2xs text-slate-500 uppercase">{SMART_LETTER[s.key] || s.key}</div>
                  <div className="text-sm text-slate-800 mt-0.5">{s.value}</div>
                </div>
              </div>
            ))
          ) : (
            <div className="text-xs text-slate-400">未填写 SMART</div>
          )}
        </div>
      </section>

      {/* 量化验收（plan_action） */}
      <section>
        <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2 flex items-center gap-1.5">
          <Activity className="h-3.5 w-3.5" />
          量化验收（{detail.actions?.length || 0} 个动作）
        </h3>
        {detail.actions && detail.actions.length > 0 ? (
          <div className="space-y-2">
            {detail.actions.map((act) => (
              <ActionRow key={act.id} action={act} />
            ))}
          </div>
        ) : (
          <div className="text-xs text-slate-400">未配置动作</div>
        )}
      </section>

      {/* P2 §4.7 阶段验收（PDCA 闭环） */}
      <StageCheckpointSection detail={detail} onUpdated={() => onRefreshDetail?.()} />

      {/* 审批意见 */}
      {detail.approval_status === 'REJECTED' && (
        <section>
          <h3 className="text-xs font-semibold text-rose-600 uppercase tracking-wider mb-2 flex items-center gap-1.5">
            <XCircle className="h-3.5 w-3.5" />
            驳回原因
          </h3>
          <div className="rounded-md border border-rose-200 bg-rose-50/50 p-3 text-sm text-rose-700">
            计划被驳回，请根据审批意见调整后重新提交。
          </div>
        </section>
      )}
    </div>
  );
}

function ActionRow({ action }: { action: PlanAction }) {
  const baseline = action.baseline ?? 0;
  const target = action.target ?? 0;
  const actual = action.actual ?? 0;
  const hasActual = action.actual != null;
  const progress = hasActual && target > 0
    ? Math.min(100, Math.round((actual / target) * 100))
    : 0;
  const progressColor = progress >= 100
    ? 'bg-emerald-500'
    : progress >= 50
      ? 'bg-amber-500'
      : 'bg-rose-500';

  return (
    <div className="rounded-md border border-slate-200 bg-white p-3">
      <div className="flex items-center justify-between mb-1.5">
        <div className="text-sm font-medium text-slate-800">
          {action.target_metric || '未命名指标'}
        </div>
        <div className="text-2xs text-slate-500">
          基线 {baseline} → 目标 {target}
        </div>
      </div>
      {hasActual && (
        <div className="space-y-1">
          <div className="flex items-center justify-between text-2xs text-slate-500">
            <span>当前 actual：<span className="font-semibold text-slate-700">{actual}</span></span>
            <span>达成 {progress}%</span>
          </div>
          <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden">
            <div className={`h-full ${progressColor} transition-all`} style={{ width: `${progress}%` }} />
          </div>
          {action.checkpoint_at && (
            <div className="text-2xs text-slate-400 mt-1 flex items-center gap-1">
              <Clock className="h-3 w-3" />
              截至 {action.checkpoint_at.slice(0, 10)} · {action.note || '阶段目标'}
            </div>
          )}
        </div>
      )}
      {!hasActual && (
        <div className="text-2xs text-slate-400">尚未更新 checkpoint</div>
      )}
    </div>
  );
}

function Row({ icon: Icon, label, value }: { icon: typeof User; label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-center gap-2">
      <Icon className="h-3.5 w-3.5 text-slate-400 shrink-0" />
      <span className="text-2xs text-slate-500 w-16 shrink-0">{label}</span>
      <span className="text-sm text-slate-800">{value}</span>
    </div>
  );
}

// ============================================================
// 新建 SMART 计划模态框
// ============================================================
function CreatePlanModal({ onClose, onCreated }: { onClose: () => void; onCreated: () => void }) {
  const user = useAuthStore((s) => s.user);
  const [caseId, setCaseId] = useState('');
  const [dueAt, setDueAt] = useState('');
  const [smart, setSmart] = useState<SmartItem[]>([
    { key: 'S', value: '' },
    { key: 'M', value: '' },
    { key: 'A', value: '' },
    { key: 'R', value: '' },
    { key: 'T', value: '' },
  ]);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const updateSmart = (idx: number, value: string) => {
    setSmart((prev) => prev.map((s, i) => (i === idx ? { ...s, value } : s)));
  };

  const valid = caseId && dueAt && smart.every((s) => s.value.trim());

  const handleSubmit = async () => {
    if (!valid) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      // 注：实际生产应先有 case_id 选择器；MVP 简化为用户输入
      await fetch('/api/cases/cases/' + caseId + '/improvement-plans', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${localStorage.getItem('token') || ''}`,
        },
        body: JSON.stringify({
          owner: user?.user_id || 'u_rep',
          smart_items: smart,
          due_at: dueAt,
          actions: [],
        }),
      }).then((r) => {
        if (!r.ok) throw new Error('提交失败');
        return r.json();
      });
      onCreated();
    } catch (e) {
      setSubmitError(e instanceof Error ? e.message : '提交失败');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title="新建 SMART 改进计划" onClose={onClose} wide busy={submitting}>
        {/* Body */}
        <div className="p-5 space-y-4">
          <div className="text-xs text-slate-500">
            SMART 5 项是改进计划质量门禁：5 项都需填写才能提交审批。
          </div>

          {/* Case ID */}
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              关联诊断卡 ID <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              value={caseId}
              onChange={(e) => setCaseId(e.target.value)}
              placeholder="例：case_xxxxxxxx"
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>

          {/* Due At */}
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              截止时间 <span className="text-rose-500">*</span>
            </label>
            <input
              type="date"
              value={dueAt}
              onChange={(e) => setDueAt(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>

          {/* SMART 5 项 */}
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-2">
              SMART 5 项 <span className="text-rose-500">*</span>
            </label>
            <div className="space-y-2">
              {smart.map((s, idx) => (
                <div key={s.key} className="flex items-start gap-2">
                  <span className={`shrink-0 inline-flex items-center justify-center h-7 w-7 rounded-full text-xs font-semibold border mt-0.5 ${SMART_COLOR[s.key] || 'bg-slate-100 text-slate-700 border-slate-200'}`}>
                    {s.key}
                  </span>
                  <div className="flex-1">
                    <div className="text-2xs text-slate-500 mb-0.5">{SMART_LETTER[s.key]}</div>
                    <textarea
                      value={s.value}
                      onChange={(e) => updateSmart(idx, e.target.value)}
                      rows={2}
                      className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
                      placeholder={`请填写${SMART_LETTER[s.key]}部分`}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>

          {submitError && (
            <div className="rounded-md border border-rose-200 bg-rose-50/50 p-3 flex items-start gap-2 text-sm text-rose-700">
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
              {submitError}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-2 p-4 border-t border-slate-200 bg-slate-50">
          <button
            onClick={onClose}
            className="px-3 py-1.5 rounded-md border border-slate-300 text-slate-700 text-sm hover:bg-slate-100"
          >
            取消
          </button>
          <button
            onClick={handleSubmit}
            disabled={!valid || submitting}
            className="px-3 py-1.5 rounded-md bg-blue-600 text-white text-sm font-medium hover:bg-blue-700 disabled:bg-slate-300 disabled:cursor-not-allowed inline-flex items-center gap-1.5"
          >
            {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            提交审批
          </button>
        </div>
    </Modal>
  );
}

// ============================================================
// P2 §4.7 阶段验收（PDCA 闭环）— 仅在「已批准」后启用
// ============================================================
function StageCheckpointSection({
  detail,
  onUpdated,
}: {
  detail: PlanDetail;
  onUpdated?: () => void;
}) {
  const checkpointAt = detail.checkpoint_at;
  const rate = detail.attainment_rate;
  const cleared = detail.signal_cleared === 1;
  const canCheckpoint = detail.approval_status === 'APPROVED' || detail.approval_status === 'IN_PROGRESS';

  const [editing, setEditing] = useState(false);
  const [rateInput, setRateInput] = useState<string>(rate != null ? String(Math.round(rate * 100)) : '');
  const [clearedInput, setClearedInput] = useState<boolean>(cleared);
  const [submitting, setSubmitting] = useState(false);

  const rateNum = Number(rateInput);
  const rateValid = rateInput === '' || (Number.isFinite(rateNum) && rateNum >= 0 && rateNum <= 100);

  const handleSubmit = async () => {
    if (!rateValid) return;
    setSubmitting(true);
    try {
      await api.workflows.stageCheckpoint(detail.id, {
        attainment_rate: rateInput === '' ? undefined : rateNum / 100,
        signal_cleared: clearedInput,
      });
      setEditing(false);
      onUpdated?.();
    } catch {
      // 拦截器已 toast
    } finally {
      setSubmitting(false);
    }
  };

  // 达成率展示色
  const rateColor =
    rate == null
      ? 'text-slate-400'
      : rate >= 0.9
        ? 'text-emerald-600'
        : rate >= 0.6
          ? 'text-amber-600'
          : 'text-rose-600';

  return (
    <section>
      <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2 flex items-center gap-1.5">
        <TrendingUp className="h-3.5 w-3.5" />
        阶段验收（PDCA）
      </h3>
      <div className="rounded-md border border-slate-200 bg-slate-50/50 p-3 space-y-2">
        {/* 现状摘要 */}
        <div className="grid grid-cols-3 gap-3 text-sm">
          <div>
            <div className="text-2xs text-slate-500">检查点时间</div>
            <div className="text-slate-800">
              {checkpointAt ? checkpointAt.slice(0, 10) : <span className="text-slate-400">未验收</span>}
            </div>
          </div>
          <div>
            <div className="text-2xs text-slate-500">达成率</div>
            <div className={`font-semibold ${rateColor}`}>
              {rate != null ? `${Math.round(rate * 100)}%` : <span className="text-slate-400 font-normal">—</span>}
            </div>
          </div>
          <div>
            <div className="text-2xs text-slate-500">信号是否解除</div>
            <div>
              {detail.signal_cleared == null ? (
                <span className="text-slate-400">—</span>
              ) : cleared ? (
                <span className="inline-flex items-center gap-1 text-emerald-700">
                  <CheckCircle2 className="h-3.5 w-3.5" /> 已解除
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-rose-600">
                  <XCircle className="h-3.5 w-3.5" /> 未解除
                </span>
              )}
            </div>
          </div>
        </div>

        {/* 操作区 */}
        {canCheckpoint && !editing && (
          <button
            type="button"
            onClick={() => {
              setRateInput(rate != null ? String(Math.round(rate * 100)) : '');
              setClearedInput(cleared);
              setEditing(true);
            }}
            className="text-xs text-blue-600 hover:text-blue-700 inline-flex items-center gap-1"
          >
            <TrendingUp className="h-3 w-3" />
            {checkpointAt ? '更新验收' : '提交阶段验收'}
          </button>
        )}

        {editing && (
          <div className="space-y-2 pt-2 border-t border-slate-200">
            <div className="flex items-center gap-2">
              <label className="text-2xs text-slate-600 shrink-0 w-16">达成率 %</label>
              <input
                type="number"
                min={0}
                max={100}
                value={rateInput}
                onChange={(e) => setRateInput(e.target.value)}
                className="w-20 rounded border border-slate-300 px-2 py-1 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
                placeholder="0-100"
              />
              {!rateValid && (
                <span className="text-2xs text-rose-600">需 0-100</span>
              )}
            </div>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={clearedInput}
                onChange={(e) => setClearedInput(e.target.checked)}
                className="rounded border-slate-300"
              />
              <span>信号已解除</span>
            </label>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleSubmit}
                disabled={!rateValid || submitting}
                className="px-2.5 py-1 rounded-md bg-blue-600 text-white text-xs hover:bg-blue-700 disabled:bg-slate-300 disabled:cursor-not-allowed inline-flex items-center gap-1"
              >
                {submitting && <Loader2 className="h-3 w-3 animate-spin" />}
                保存
              </button>
              <button
                type="button"
                onClick={() => setEditing(false)}
                disabled={submitting}
                className="px-2.5 py-1 rounded-md border border-slate-300 text-slate-700 text-xs hover:bg-slate-100"
              >
                取消
              </button>
            </div>
          </div>
        )}

        {!canCheckpoint && (
          <div className="text-2xs text-slate-400">
            计划批准后开放阶段验收
          </div>
        )}
      </div>
    </section>
  );
}

// ============================================================
// 工具函数
// ============================================================
function safeParse<T>(s: string, fallback: T): T {
  try {
    return JSON.parse(s) as T;
  } catch {
    return fallback;
  }
}
