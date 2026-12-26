// 集团业务诊断 - 风险传导链（提案 §3.2）
// 业务价值：4 层管理穿透视角（rep → district → region → big region）
//   高层一眼看清红/黑灯风险的影响面（提案 §3.2 #1）
// 关键：
//   1) summary 区显示红灯代表数 / 影响各级经理数 / 最大深度
//   2) 节点可点击跳转该主体的诊断卡列表（演示：弹窗显示代表名）
//   3) 节点间垂直连接线 + 箭头 CSS 实现
import { useCallback, useEffect, useState } from 'react';
import {
  ArrowDown,
  ChevronRight,
  Loader2,
  Users,
  AlertOctagon,
  type LucideIcon,
} from 'lucide-react';
import { api } from '@/services/api';
import { Skeleton } from './Skeleton';
import { ColorBadge } from './ColorBadge';
import type { RiskPropagationReport } from '@/types';

export interface RiskPropagationProps {
  /** YYYY-MM；默认本月 */
  period?: string;
}

const LAYER_META: Record<
  number,
  { icon: LucideIcon; bg: string; border: string; text: string }
> = {
  1: { icon: Users,        bg: 'bg-rose-50/40',    border: 'border-rose-200',    text: 'text-rose-700' },
  2: { icon: Users,        bg: 'bg-amber-50/40',   border: 'border-amber-200',   text: 'text-amber-700' },
  3: { icon: Users,        bg: 'bg-blue-50/40',    border: 'border-blue-200',    text: 'text-blue-700' },
  4: { icon: AlertOctagon, bg: 'bg-slate-50/60',   border: 'border-slate-300',   text: 'text-slate-700' },
};

export function RiskPropagation({ period }: RiskPropagationProps) {
  const [data, setData] = useState<RiskPropagationReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetch = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const d = await api.dashboard.riskPropagation(period);
      setData(d);
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载传导链失败');
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => { void fetch(); }, [fetch]);

  if (loading && !data) return <Skeleton variant="card" height={280} />;
  if (error) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50/50 p-3 text-sm text-rose-700">
        {error}
      </div>
    );
  }
  if (!data) return null;

  const { summary, layers } = data;

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 space-y-3">
      {/* 标题 */}
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-slate-800 flex items-center gap-1.5">
            <AlertOctagon className="h-4 w-4 text-rose-500" />
            风险传导链（v3.2 · 管理穿透）
          </h3>
          <p className="text-2xs text-slate-500 mt-0.5">
            期间 {summary.period} · 4 层管理穿透
          </p>
        </div>
        <button
          type="button"
          onClick={() => void fetch()}
          disabled={loading}
          className="text-2xs px-2 py-1 text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded transition disabled:opacity-50"
        >
          {loading ? <Loader2 className="h-3 w-3 animate-spin" /> : '刷新'}
        </button>
      </div>

      {/* summary 4 项 */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
        <SummaryItem label="红灯代表" value={summary.red_reps} tone="rose" />
        <SummaryItem label="影响地区经理" value={summary.affected_districts} tone="amber" />
        <SummaryItem label="影响区域经理" value={summary.affected_regions} tone="blue" />
        <SummaryItem label="最大传导深度" value={summary.max_depth} tone="slate" />
      </div>

      {/* 4 层传导链 */}
      <div className="space-y-2">
        {layers.map((layer, idx) => {
          const meta = LAYER_META[layer.layer] || LAYER_META[1];
          const Icon = meta.icon;
          const isLast = idx === layers.length - 1;
          return (
            <div key={layer.position_code}>
              <div
                className={`rounded-md border ${meta.border} ${meta.bg} p-3`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-start gap-2 flex-1 min-w-0">
                    <Icon className={`h-4 w-4 ${meta.text} shrink-0 mt-0.5`} />
                    <div className="flex-1 min-w-0">
                      <div className={`text-sm font-semibold ${meta.text}`}>
                        {layer.label_zh}
                        <span className="text-2xs text-slate-500 ml-1">
                          Layer {layer.layer} · {layer.position_code}
                        </span>
                      </div>
                      <div className="text-2xs text-slate-500 mt-0.5">
                        在职 {layer.total_persons} 人 · 红黑灯{' '}
                        <span className="font-semibold text-rose-600">
                          {layer.red_black_count}
                        </span>{' '}
                        · 比例{' '}
                        <span className="font-semibold text-rose-600">
                          {(layer.red_black_rate * 100).toFixed(1)}%
                        </span>
                      </div>
                    </div>
                  </div>
                  <ColorBadge color={layer.max_color} size="sm" showLabel={false} />
                </div>

                {/* 代表样本 */}
                {layer.sample_subjects.length > 0 && (
                  <div className="mt-2 flex items-center gap-1.5 flex-wrap">
                    <span className="text-2xs text-slate-500">Top 主体：</span>
                    {layer.sample_subjects.map((s) => (
                      <button
                        key={s.person_id}
                        type="button"
                        onClick={() => {
                          // 演示：弹窗提示跳转（避免引入更多依赖）
                          alert(
                            `跳转该主体诊断卡：${s.person_name}（${s.person_id}）`
                          );
                        }}
                        className="inline-flex items-center gap-1 text-2xs px-1.5 py-0.5 bg-white border border-slate-200 rounded hover:border-blue-300 hover:bg-blue-50 transition"
                      >
                        {s.person_name}
                        <ChevronRight className="h-3 w-3" />
                      </button>
                    ))}
                  </div>
                )}
              </div>
              {!isLast && (
                <div className="flex justify-center my-1">
                  <ArrowDown className="h-4 w-4 text-slate-400" />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function SummaryItem({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone: 'rose' | 'amber' | 'blue' | 'slate';
}) {
  const TONE_CLS: Record<string, string> = {
    rose: 'border-rose-200 bg-rose-50/50 text-rose-700',
    amber: 'border-amber-200 bg-amber-50/50 text-amber-700',
    blue: 'border-blue-200 bg-blue-50/50 text-blue-700',
    slate: 'border-slate-200 bg-slate-50 text-slate-700',
  };
  return (
    <div className={`rounded-md border ${TONE_CLS[tone]} px-3 py-2`}>
      <div className="text-2xs">{label}</div>
      <div className="text-xl font-semibold mt-0.5">{value}</div>
    </div>
  );
}

export default RiskPropagation;
