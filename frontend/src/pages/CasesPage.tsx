// 集团业务诊断 - 诊断卡列表页
// 灯色筛选 + 卡片网格 + 顶部统计徽章
// M4 v2.0：双轨人工对照（准确率徽章 + 不一致筛选）
import { useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { CasePreview } from '@/components/CasePreview';
import { PageHeader } from '@/components/layout/PageHeader';
import { useAppStore } from '@/store/appStore';
import { motion } from 'framer-motion';
import { FileText, Target } from 'lucide-react';
import { api } from '@/services/api';
import { useAuthStore } from '@/store/authStore';
import { ColorBadge } from '@/components/ColorBadge';
import { DiagnosticCard } from '@/components/DiagnosticCard';
import { Skeleton } from '@/components/Skeleton';
import type { Color, DiagnosticCase } from '@/types';

// 灯色筛选选项
type ColorFilter = Color | 'ALL';
const COLOR_OPTIONS: ColorFilter[] = ['ALL', 'GREEN', 'YELLOW', 'RED', 'BLACK'];

// 从 case 上安全读取 color 扩展字段（后端可能在 case 上挂载灯色）
function readCaseColor(c: DiagnosticCase): Color | undefined {
  if (!c || typeof c !== 'object') return undefined;
  const obj = c as unknown as Record<string, unknown>;
  const v = obj.color;
  if (v === 'GREEN' || v === 'YELLOW' || v === 'RED' || v === 'BLACK') {
    return v;
  }
  return undefined;
}

export default function CasesPage() {
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const projectId = useAppStore((s) => s.selectedProjectId);
  const canRead = hasPermission('case:read_own') || hasPermission('case:read_all');
  const [selectedColor, setSelectedColor] = useState<ColorFilter>('ALL');
  const [onlyMismatch, setOnlyMismatch] = useState(false);
  const [preview, setPreview] = useState<DiagnosticCase | null>(null);
  const [pagination, setPagination] = useState({ projectId, page: 1 });
  const page = pagination.projectId === projectId ? pagination.page : 1;
  const PAGE_SIZE = 20;
  const query = useQuery({
    queryKey: ['cases', 'list', projectId, selectedColor, onlyMismatch, page],
    queryFn: () => api.cases.list({
      page, size: PAGE_SIZE, mismatch: onlyMismatch, project_id: projectId ?? undefined,
      color: selectedColor === 'ALL' ? undefined : selectedColor,
    }),
    placeholderData: (previous, previousQuery) =>
      previousQuery?.queryKey[2] === projectId && previousQuery.queryKey[3] === selectedColor
        && previousQuery.queryKey[4] === onlyMismatch ? keepPreviousData(previous) : undefined,
    enabled: canRead,
  });
  const accuracy = useQuery({
    queryKey: ['dashboard', 'accuracy'], queryFn: () => api.dashboard.accuracy(), enabled: canRead,
  }).data;
  const displayedCases = query.data?.items ?? [];
  const total = query.data?.total ?? 0;
  const colorCounts = query.data?.color_counts;
  const loading = query.isPending;
  const error = query.isError ? '加载诊断卡列表失败' : null;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const goPage = (p: number) => { if (p >= 1 && p <= totalPages) setPagination({ projectId, page: p }); };
  const changeColor = (color: ColorFilter) => { setSelectedColor(color); goPage(1); };

  // 权限不足提示
  if (!canRead) {
    return (
      <div>
        <div className="px-4 py-3 bg-yellow-50 border border-yellow-200 rounded-md text-sm text-yellow-700">
          无诊断卡查看权限
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <PageHeader title="诊断卡" />

      {/* 顶部统计徽章 */}
      <div className="flex items-center gap-2 flex-wrap">
        {COLOR_OPTIONS.filter((option): option is Color => option !== 'ALL').map((color) => (
          <div
            key={color}
            className="inline-flex items-center gap-2 px-3 py-1.5 bg-white border border-slate-200 rounded-md"
          >
            <ColorBadge color={color} size="sm" />
            <span className="text-sm font-semibold text-slate-700 tabular-nums">
              {colorCounts?.[color] ?? "—"}
            </span>
          </div>
        ))}
        {/* M4 双轨准确率徽章 */}
        {accuracy && accuracy.total_labeled > 0 && (
          <div className="inline-flex items-center gap-2 px-3 py-1.5 bg-purple-50 border border-purple-200 rounded-md ml-auto">
            <Target className="h-3.5 w-3.5 text-purple-600" />
            <span className="text-xs text-purple-700">M4 双轨准确率</span>
            <span className="text-sm font-semibold text-purple-700 tabular-nums">
              {(accuracy.accuracy * 100).toFixed(1)}%
            </span>
            <span className="text-xs text-purple-500">
              ({accuracy.agreement_count}/{accuracy.total_labeled})
            </span>
          </div>
        )}
      </div>

      {/* 灯色筛选 */}
      <div className="flex items-center gap-1.5 flex-wrap">
        <span className="text-xs text-slate-500 mr-1">
          {'灯色筛选'}：
        </span>
        {COLOR_OPTIONS.map((opt) => {
          const active = selectedColor === opt;
          if (opt === 'ALL') {
            return (
              <button
                key={opt}
                type="button"
                onClick={() => changeColor('ALL')}
                className={`px-3 py-1 text-sm border rounded-md transition ${
                  active
                    ? 'bg-slate-800 text-white border-slate-800'
                    : 'bg-white text-slate-600 border-slate-300 hover:bg-slate-50'
                }`}
              >
                {'全部'}
              </button>
            );
          }
          return (
            <button
              key={opt}
              type="button"
              onClick={() => changeColor(opt)}
              className={`px-3 py-1 text-sm border rounded-md transition ${
                active
                  ? 'bg-slate-800 border-slate-800'
                  : 'bg-white border-slate-300 hover:bg-slate-50'
              }`}
            >
              <ColorBadge color={opt} size="sm" />
            </button>
          );
        })}

        {/* M4 双轨：仅看不一致开关 */}
        <label className="ml-auto inline-flex items-center gap-1.5 px-2 py-1 text-xs text-slate-600 cursor-pointer">
          <input
            type="checkbox"
            checked={onlyMismatch}
            onChange={(e) => { setOnlyMismatch(e.target.checked); goPage(1); }}
            className="h-3 w-3 rounded border-slate-300 text-purple-600 focus:ring-purple-500"
          />
          仅看不一致（{accuracy?.disagreement_count ?? 0}）
        </label>
      </div>

      {/* 错误提示 */}
      {error && (
        <div className="px-4 py-3 bg-red-50 border border-red-200 rounded-md text-sm text-red-700">
          {error}
        </div>
      )}

      {/* 卡片网格 */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} variant="card" height={200} />
          ))}
        </div>
      ) : displayedCases.length === 0 ? (
        <div className="bg-white rounded-lg border border-slate-200 p-12 text-center">
          <FileText className="h-8 w-8 text-slate-300 mx-auto mb-2" />
          <p className="text-sm text-slate-400">
            {onlyMismatch ? '无不一致诊断卡' : '暂无诊断卡'}
          </p>
        </div>
      ) : (
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4"
        >
          {displayedCases.map((c) => {
            const sysColor = readCaseColor(c);
            const manColor = c.manual_color;
            const mismatch = sysColor && manColor && sysColor !== manColor;
            return (
              <div key={c.id} className="relative">
                <DiagnosticCard
                  case={c}
                  compact
                  onClick={() => setPreview(c)}
                  dispositionTags={c.response_level === "P0" || c.response_level === "P1" || c.response_level === "P2" ? [c.response_level] : undefined}
                />
                {/* M4 双轨角标：人工 vs 系统一致/不一致 */}
                {manColor && (
                  <div
                    className={`absolute top-2 right-2 inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] border ${
                      mismatch
                        ? 'bg-orange-50 border-orange-200 text-orange-700'
                        : 'bg-emerald-50 border-emerald-200 text-emerald-700'
                    }`}
                    title={c.manual_note ?? ''}
                  >
                    <span>人工:</span>
                    <ColorBadge color={manColor} size="sm" showLabel={false} />
                    {mismatch && (
                      <span className="ml-0.5">≠ 系统 {sysColor}</span>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </motion.div>
      )}

      {/* 分页控件 */}
      {!loading && total > PAGE_SIZE && (
        <div className="flex items-center justify-between text-sm text-slate-500">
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
