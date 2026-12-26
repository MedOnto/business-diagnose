// 申诉管理 - 4 Tab 业务视图 + 详情面板（K-2 随访闭环 · 实质化）
// 业务说明：申诉是"诊断→响应"的关键节点。诊断卡发布后，代表可对结果提出申诉
// （解释/补充/改进建议），地区经理/区域经理/管理部裁决，闭环率与 PDCA 高度相关。
//
// 4 Tab 业务视图（K-2 闭环 + K-6 治理）：
//   待我处理 - 我是 manager 且有未裁决申诉
//   我提交的 - 我（代表）发起的所有申诉
//   我裁决的 - 我（经理）已裁决的所有申诉
//   全部历史 - 治理角色（需 case:read_all 权限）
import { useEffect, useState, useCallback } from 'react';
import {
  Heart, AlertCircle, Loader2, ChevronRight, User, Building2, Tag, FileText,
  Clock, CheckCircle2, XCircle, ChevronLeft, ListFilter, History, Inbox,
} from 'lucide-react';
import { api } from '@/services/api';
import { useAuthStore } from '@/store/authStore';

type TabKey = 'pending' | 'mine' | 'decided' | 'all';

interface AppealItem {
  id: string;
  case_id: string;
  appellant: string;
  reason: string;
  status: string;
  decision: string | null;
  decided_by: string | null;
  decided_at: string | null;
  comment: string | null;
  created_at: string;
  subject_id?: string;
  case_color?: string;
  case_status?: string;
  period?: string;
}

interface AppealDetail {
  id: string;
  case_id: string;
  appellant: string;
  reason: string;
  evidence: unknown;
  status: string;
  decision: string | null;
  decided_by: string | null;
  decided_at: string | null;
  comment: string | null;
  case_color?: string;
  case_status?: string;
  period?: string;
  signals: Array<{ color: string; classification?: string; metric_snapshot_id?: string }>;
  case: Record<string, any>;
}

const TABS: Array<{ key: TabKey; label: string; icon: typeof Inbox }> = [
  { key: 'pending', label: '待我处理', icon: Inbox },
  { key: 'mine', label: '我提交的', icon: FileText },
  { key: 'decided', label: '我裁决的', icon: CheckCircle2 },
  { key: 'all', label: '全部历史', icon: History },
];

const STATUS_BADGE: Record<string, { label: string; cls: string }> = {
  APPEALED: { label: '待裁决', cls: 'bg-amber-50 text-amber-700 border-amber-200' },
  APPROVED: { label: '已批准', cls: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  REJECTED: { label: '已驳回', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  PARTIAL: { label: '部分采纳', cls: 'bg-blue-50 text-blue-700 border-blue-200' },
  NO_APPEAL: { label: '未申诉', cls: 'bg-slate-50 text-slate-600 border-slate-200' },
};

const COLOR_DOT: Record<string, string> = {
  RED: 'bg-rose-500',
  YELLOW: 'bg-amber-500',
  GREEN: 'bg-emerald-500',
  BLACK: 'bg-slate-900',
};

export default function AppealsPage() {
  const user = useAuthStore((s) => s.user);

  const [tab, setTab] = useState<TabKey>('pending');
  const [items, setItems] = useState<AppealItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<AppealDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [tabCounts, setTabCounts] = useState<Record<TabKey, number>>({
    pending: 0, mine: 0, decided: 0, all: 0,
  });

  // 加载列表
  const fetchList = useCallback(async (tabKey: TabKey) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.cases.appeals.list({ tab: tabKey, page: 1, size: 50 });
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
      const d = await api.cases.appeals.detail(id);
      setDetail(d);
    } catch (e) {
      setDetail(null);
      console.error('加载详情失败', e);
    } finally {
      setDetailLoading(false);
    }
  }, []);

  // Tab 切换时
  useEffect(() => {
    fetchList(tab);
    setSelectedId(null);
    setDetail(null);
  }, [tab, fetchList]);

  // 选中条目时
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
            <Heart className="h-6 w-6 text-rose-600" />
            我的申诉
          </h1>
          <p className="text-sm text-slate-500 mt-1">对诊断结果提出申诉并跟踪裁决</p>
        </div>
        <div className="text-xs text-slate-500">
          当前用户：<span className="font-medium text-slate-700">{user?.user_id || '-'}</span>
        </div>
      </div>

      {/* 通俗说明卡（K-6 · 治理透明） */}
      <div className="rounded-lg border border-blue-200 bg-blue-50/50 p-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-sm">
          <div>
            <div className="text-2xs text-slate-500 uppercase tracking-wide">谁用</div>
            <div className="text-sm text-slate-800 mt-0.5">代表（提交）/ 地区经理/区域经理/管理部（裁决）/ 治理角色（审计）</div>
          </div>
          <div>
            <div className="text-2xs text-slate-500 uppercase tracking-wide">什么时候用</div>
            <div className="text-sm text-slate-800 mt-0.5">诊断卡发布后，代表对红黄黑灯有异议时提交申诉；经理 7 天内裁决</div>
          </div>
          <div>
            <div className="text-2xs text-slate-500 uppercase tracking-wide">决定什么</div>
            <div className="text-sm text-slate-800 mt-0.5">是否推翻原诊断 → 进入次月复核（K-2 闭环）→ 沉淀到 5 库 6 对象</div>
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
                    ? 'border-rose-500 text-rose-600'
                    : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
                }`}
              >
                <Icon className="h-4 w-4" />
                {tt.label}
                {tabCounts[tt.key] > 0 && (
                  <span className={`ml-1 px-1.5 py-0.5 text-2xs rounded-full ${
                    isActive ? 'bg-rose-100 text-rose-700' : 'bg-slate-100 text-slate-600'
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
                {tab === 'pending' && '当前没有待你处理的申诉'}
                {tab === 'mine' && '你还没有提交过申诉'}
                {tab === 'decided' && '你还没有裁决过申诉'}
                {tab === 'all' && '暂无任何申诉记录'}
              </div>
            </div>
          ) : (
            items.map((a) => {
              const badge = STATUS_BADGE[a.status] || STATUS_BADGE.NO_APPEAL;
              const isSelected = selectedId === a.id;
              return (
                <button
                  key={a.id}
                  onClick={() => setSelectedId(a.id)}
                  className={`w-full text-left rounded-lg border p-3 transition ${
                    isSelected
                      ? 'border-rose-300 bg-rose-50/40 shadow-sm'
                      : 'border-slate-200 bg-white hover:border-slate-300 hover:shadow-sm'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 text-sm">
                        <User className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                        <span className="font-medium text-slate-800 truncate">
                          {a.appellant}
                        </span>
                        {a.case_color && (
                          <span className={`h-2 w-2 rounded-full ${COLOR_DOT[a.case_color] || 'bg-slate-300'}`} />
                        )}
                      </div>
                      <div className="text-xs text-slate-500 mt-0.5 truncate flex items-center gap-1.5">
                        <Building2 className="h-3 w-3 shrink-0" />
                        {a.subject_id} · {a.period}
                      </div>
                      <div className="text-xs text-slate-600 mt-1.5 line-clamp-2">
                        {a.reason || '（无申诉理由）'}
                      </div>
                    </div>
                    <span className={`shrink-0 text-2xs px-1.5 py-0.5 rounded border ${badge.cls}`}>
                      {badge.label}
                    </span>
                  </div>
                  <div className="flex items-center justify-between mt-2 text-2xs text-slate-400">
                    <span className="flex items-center gap-1">
                      <Clock className="h-3 w-3" />
                      {a.created_at?.slice(0, 16) || '-'}
                    </span>
                    {isSelected ? (
                      <ChevronLeft className="h-3 w-3 rotate-180" />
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
                <AppealDetailView detail={detail} />
              ) : (
                <div className="p-8 text-center text-sm text-rose-600">详情加载失败</div>
              )
            ) : (
              <div className="p-8 text-center">
                <FileText className="h-10 w-10 text-slate-200 mx-auto mb-2" />
                <div className="text-sm text-slate-500">从左侧选择一条申诉查看详情</div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* 底部统计 */}
      <div className="text-2xs text-slate-400 text-right">
        共 {total} 条 · 当前 Tab：{TABS.find((t) => t.key === tab)?.label}
      </div>
    </div>
  );
}

// ============================================================
// 详情面板子组件
// ============================================================
function AppealDetailView({ detail }: { detail: AppealDetail }) {
  const badge = STATUS_BADGE[detail.status] || STATUS_BADGE.NO_APPEAL;

  return (
    <div className="space-y-4">
      {/* 头部 */}
      <div className="flex items-start justify-between">
        <div>
          <div className="flex items-center gap-2 text-base font-semibold text-slate-800">
            <Tag className="h-4 w-4 text-rose-500" />
            申诉 {detail.id}
            <span className={`text-2xs px-1.5 py-0.5 rounded border ${badge.cls}`}>
              {badge.label}
            </span>
          </div>
          <div className="text-xs text-slate-500 mt-1">
            关联诊断卡：<span className="font-mono">{detail.case_id}</span> · 周期 {detail.period}
          </div>
        </div>
      </div>

      {/* 诊断卡摘要 */}
      <section>
        <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">
          关联诊断卡
        </h3>
        <div className="rounded-md border border-slate-200 bg-slate-50/50 p-3 space-y-1.5 text-sm">
          <Row icon={User} label="对象" value={detail.case?.subject_id ?? '-'} />
          <Row icon={Building2} label="组织" value={`${detail.case?.org_id || '-'} · ${detail.case?.org_level || '-'}`} />
          <Row icon={Tag} label="灯色" value={
            <span className="flex items-center gap-1.5">
              <span className={`h-2 w-2 rounded-full ${COLOR_DOT[detail.case_color || ''] || 'bg-slate-300'}`} />
              {detail.case_color || '-'}
            </span>
          } />
          <Row icon={Clock} label="状态" value={detail.case?.status ?? '-'} />
        </div>
      </section>

      {/* 证据链（信号灯色） */}
      {detail.signals && detail.signals.length > 0 && (
        <section>
          <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">
            证据链（{detail.signals.length} 条信号）
          </h3>
          <div className="space-y-1.5">
            {detail.signals.slice(0, 5).map((s, i) => (
              <div key={i} className="rounded-md border border-slate-200 bg-white p-2.5 text-xs flex items-center gap-2">
                <span className={`h-2 w-2 rounded-full ${COLOR_DOT[s.color] || 'bg-slate-300'}`} />
                <span className="font-mono text-slate-500 w-6">{i + 1}</span>
                <span className="text-slate-700 flex-1">{s.classification || '信号'}</span>
                <span className="text-slate-400 text-2xs">{s.metric_snapshot_id?.slice(0, 8) || '-'}</span>
              </div>
            ))}
            {detail.signals.length > 5 && (
              <div className="text-2xs text-slate-400 text-center">
                还有 {detail.signals.length - 5} 条…
              </div>
            )}
          </div>
        </section>
      )}

      {/* 申诉理由 */}
      <section>
        <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">
          申诉理由
        </h3>
        <div className="rounded-md border border-amber-200 bg-amber-50/40 p-3 text-sm text-slate-700">
          {detail.reason || '（无）'}
        </div>
      </section>

      {/* 裁决结果 */}
      {detail.status !== 'APPEALED' && (
        <section>
          <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2 flex items-center gap-1.5">
            {detail.decision === 'APPROVED' ? (
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
            ) : (
              <XCircle className="h-3.5 w-3.5 text-rose-500" />
            )}
            裁决结果
          </h3>
          <div className="rounded-md border border-slate-200 bg-white p-3 space-y-1.5 text-sm">
            <Row label="裁决" value={detail.decision || '-'} />
            <Row label="裁决人" value={detail.decided_by || '-'} />
            <Row label="裁决时间" value={detail.decided_at?.slice(0, 16) || '-'} />
            {detail.comment && <Row label="意见" value={detail.comment} />}
          </div>
        </section>
      )}

      {/* 闭环说明 */}
      <div className="rounded-md border border-indigo-200 bg-indigo-50/40 p-3 text-2xs text-indigo-700">
        💡 申诉裁决后进入 K-2 随访闭环：次月数据验证 → 是否消除/改进 → 沉淀到 5 库 6 对象
      </div>
    </div>
  );
}

function Row({ icon: Icon, label, value }: { icon?: typeof User; label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-center gap-2 text-xs">
      {Icon && <Icon className="h-3.5 w-3.5 text-slate-400 shrink-0" />}
      <span className="text-slate-500 w-16 shrink-0">{label}</span>
      <span className="text-slate-800 flex-1">{value}</span>
    </div>
  );
}
