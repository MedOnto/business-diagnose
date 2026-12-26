// V2.0 我的诊断卡页面（多项目支持：按 selectedProjectId 过滤）
// 调用 GET /cases/my-cards，展示🔴/⚠️卡片列表
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { CasePreview } from '@/components/CasePreview';
import { PageHeader } from '@/components/layout/PageHeader';
import {
  AlertTriangle,
  Archive,
  ArrowUpRight,
  Clock,
  FileText,
  Filter,
  ShieldAlert,
} from 'lucide-react';
import { api } from '@/services/api';
import { useAppStore } from '@/store/appStore';
import { useProjectSchema } from '@/services/projectSchema';
import type { DiagnosticCase } from '@/types';

// 安全读取 color
function readColor(c: DiagnosticCase): string {
  if (!c || typeof c !== 'object') return 'GREEN';
  const obj = c as unknown as Record<string, unknown>;
  const v = obj.color;
  if (v === 'RED' || v === 'YELLOW' || v === 'GREEN' || v === 'BLACK') return v as string;
  return 'GREEN';
}

// 输出分类映射（优先使用 Schema 的 color_rules，降级到硬编码）
function outputClassFromColor(color: string, colorRules?: Record<string, { label: string; icon: string; badge: string }>): { label: string; icon: string; badge: string } {
  if (colorRules?.[color]) {
    return colorRules[color];
  }
  // 降级默认
  if (color === 'RED' || color === 'BLACK') {
    return { label: '风险', icon: '🔴', badge: 'bg-red-50 text-red-700 border-red-200' };
  }
  if (color === 'YELLOW') {
    return { label: '关注', icon: '⚠️', badge: 'bg-yellow-50 text-yellow-700 border-yellow-200' };
  }
  return { label: '常规', icon: '✅', badge: 'bg-green-50 text-green-700 border-green-200' };
}

// 工作流状态标签
function workflowStateLabel(state?: string | null): string {
  const map: Record<string, string> = {
    DRAFT: '草稿',
    DATA_READY: '数据就绪',
    DIAGNOSED: '已诊断',
    PUBLISHED: '已发布',
    FEEDBACK_PENDING: '待反馈',
    PLAN_PENDING: '待改进',
    APPROVAL_PENDING: '待审批',
    IN_PROGRESS: '执行中',
    REVIEW_PENDING: '待复核',
    CLOSED: '已关闭',
    PARTIAL: '部分完成',
    UNRESOLVED: '未解决',
  };
  return state ? (map[state] || state) : '—';
}

type ColorFilter = 'ALL' | 'RED' | 'YELLOW';

export default function MyCardsPage() {
  const selectedProjectId = useAppStore((s) => s.selectedProjectId);
  const { schema } = useProjectSchema(); // 获取当前项目类型的 Schema
  const [filter, setFilter] = useState<ColorFilter>('ALL');
  const [preview, setPreview] = useState<DiagnosticCase | null>(null);
  const [pagination, setPagination] = useState({ projectId: selectedProjectId, page: 1 });
  const page = pagination.projectId === selectedProjectId ? pagination.page : 1;
  const PAGE_SIZE = 20;
  const query = useQuery({
    queryKey: ['cases', 'mine', selectedProjectId, filter, page],
    queryFn: () => api.cases.myCards({
      page, size: PAGE_SIZE, project_id: selectedProjectId ?? undefined,
      color: filter === 'ALL' ? undefined : filter,
    }),
  });
  const cards = query.data?.items ?? [];
  const total = query.data?.total ?? 0;
  const loading = query.isPending;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const goPage = (p: number) => {
    if (p >= 1 && p <= totalPages) setPagination({ projectId: selectedProjectId, page: p });
  };

  // 统计
  const riskCount = cards.filter((c) => {
    const color = readColor(c);
    return color === 'RED' || color === 'BLACK';
  }).length;
  const concernCount = cards.filter((c) => readColor(c) === 'YELLOW').length;

  return (
    <div>
      <div className="mb-6"><PageHeader title="我的诊断卡" /></div>
      {query.isError && <p role="alert" className="mb-4 text-sm text-rose-700">无法加载诊断卡，请稍后重试。</p>}

      {/* 统计卡片 */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
        <div className="bg-white rounded-lg border border-slate-200 p-4 flex items-center gap-3">
          <div className="h-10 w-10 rounded-full bg-blue-50 flex items-center justify-center">
            <FileText className="h-5 w-5 text-blue-600" />
          </div>
          <div>
            <div className="text-2xl font-bold text-slate-900">{total}</div>
            <div className="text-xs text-slate-500">诊断卡总数</div>
          </div>
        </div>
        <div className="bg-white rounded-lg border border-red-200 p-4 flex items-center gap-3">
          <div className="h-10 w-10 rounded-full bg-red-50 flex items-center justify-center">
            <ShieldAlert className="h-5 w-5 text-red-600" />
          </div>
          <div>
            <div className="text-2xl font-bold text-red-700">{riskCount}</div>
            <div className="text-xs text-slate-500">🔴 风险（P0）</div>
          </div>
        </div>
        <div className="bg-white rounded-lg border border-yellow-200 p-4 flex items-center gap-3">
          <div className="h-10 w-10 rounded-full bg-yellow-50 flex items-center justify-center">
            <AlertTriangle className="h-5 w-5 text-yellow-600" />
          </div>
          <div>
            <div className="text-2xl font-bold text-yellow-700">{concernCount}</div>
            <div className="text-xs text-slate-500">⚠️ 关注（P1）</div>
          </div>
        </div>
      </div>

      {/* 筛选 */}
      <div className="flex items-center gap-2 mb-4">
        <Filter className="h-4 w-4 text-slate-400" />
        {(['ALL', 'RED', 'YELLOW'] as ColorFilter[]).map((f) => (
          <button
            key={f}
            onClick={() => { setFilter(f); goPage(1); }}
            className={`px-3 py-1 rounded-full text-sm border transition-colors ${
              filter === f
                ? 'bg-blue-50 text-blue-700 border-blue-200'
                : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
            }`}
          >
            {f === 'ALL' ? '全部' : f === 'RED' ? '🔴 风险' : '⚠️ 关注'}
          </button>
        ))}
      </div>

      {/* 列表 */}
      {loading ? (
        <div className="text-center py-12 text-slate-400">加载中...</div>
      ) : cards.length === 0 ? (
        <div className="text-center py-12 text-slate-400">
          <FileText className="h-12 w-12 mx-auto mb-3 opacity-30" />
          <p>暂无诊断卡</p>
        </div>
      ) : (
        <div className="space-y-3">
          {cards.map((card) => {
            const color = readColor(card);
            const oc = outputClassFromColor(color, schema?.color_rules);
            return (
              <button
                type="button"
                key={card.id}
                onClick={() => setPreview(card)}
                className="surface-card w-full p-4 text-left motion-safe:transition-shadow hover:shadow-md"
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border ${oc.badge}`}>
                      {oc.icon} {oc.label}
                    </span>
                    <span className="text-sm font-medium text-slate-900">
                      {card.case_code || card.subject_id}
                    </span>
                    <span className="text-xs text-slate-400">
                      {card.subject_id}
                    </span>
                  </div>
                  <div className="flex items-center gap-3">
                    {/* 工作流状态 */}
                    <span className="inline-flex items-center gap-1 text-xs text-slate-500">
                      <Clock className="h-3 w-3" />
                      {workflowStateLabel(card.workflow_state)}
                    </span>
                    {/* SLA */}
                    {card.workflow_sla_deadline && (
                      <span className="text-xs text-slate-400">
                        SLA: {new Date(card.workflow_sla_deadline).toLocaleDateString('zh-CN')}
                      </span>
                    )}
                    {/* 升级标识 */}
                    {card.workflow_escalated ? (
                      <span className="inline-flex items-center gap-1 text-xs text-red-600 bg-red-50 px-1.5 py-0.5 rounded">
                        <ArrowUpRight className="h-3 w-3" /> 已升级
                      </span>
                    ) : null}
                    <Archive className="h-4 w-4 text-slate-300" />
                  </div>
                </div>
                {/* 底部信息 */}
                <div className="mt-2 flex items-center gap-4 text-xs text-slate-400">
                  <span>周期: {card.created_at ? new Date(card.created_at).toLocaleDateString('zh-CN') : '—'}</span>
                  <span>状态: {card.status}</span>
                  {card.report_template && <span>模板: {card.report_template}</span>}
                </div>
              </button>
            );
          })}
        </div>
      )}

      {/* 分页控件 */}
      {!loading && total > PAGE_SIZE && (
        <div className="flex items-center justify-between text-sm text-slate-500 mt-4">
          <span>共 {total} 条 · 第 {page}/{totalPages} 页</span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => goPage(page - 1)}
              className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40 hover:bg-slate-50"
            >
              上一页
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => goPage(page + 1)}
              className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40 hover:bg-slate-50"
            >
              下一页
            </button>
          </div>
        </div>
      )}
      {preview && <CasePreview card={preview} onClose={() => setPreview(null)} />}
    </div>
  );
}
