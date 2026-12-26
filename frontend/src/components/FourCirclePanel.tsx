// 集团业务诊断 - 四圈因果驱动视图（提案 §3.1）
// 业务价值：把 12 域按"对结果的影响路径"分组为 4 圈
//   约束圈（D11/D12）→ 间接驱动圈（D3/D8/D9/D10）→ 直接驱动圈（D4-D7）→ 结果圈（D1/D2）
// 硬约束：
//   1) 域编号/名称/4 圈归属严格按架构 §2.3 / §5.2
//   2) 招待费 = D2 子项 D2-ENT，不重用 D3
//   3) 约束圈封顶原则：D11/D12 黑灯时综合健康度封顶为黑灯
//   4) 数据断点（完整度 < 60%）不判灯
// 演示：以"DashboardReport 中每域信号数最多 = 最严重灯色"作为简化推断
import { useMemo } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CircleDot,
  Layers,
  type LucideIcon,
  ShieldAlert,
} from 'lucide-react';
import { ColorBadge } from './ColorBadge';
import type { Color, DomainDashboardCard, LightColor } from '@/types';

// 4 圈顺序：约束 → 间接 → 直接 → 结果（业务因果流向）
const RING_ORDER: Array<{
  key: 'constraint' | 'indirect' | 'direct' | 'outcome';
  label_zh: string;
  label_en: string;
  bg: string;
  border: string;
  text: string;
  icon: LucideIcon;
}> = [
  {
    key: 'constraint',
    label_zh: '约束圈',
    label_en: 'Constraint',
    bg: 'bg-slate-50/70',
    border: 'border-slate-300',
    text: 'text-slate-700',
    icon: ShieldAlert,
  },
  {
    key: 'indirect',
    label_zh: '间接驱动圈',
    label_en: 'Indirect Driver',
    bg: 'bg-amber-50/60',
    border: 'border-amber-200',
    text: 'text-amber-800',
    icon: CircleDot,
  },
  {
    key: 'direct',
    label_zh: '直接驱动圈',
    label_en: 'Direct Driver',
    bg: 'bg-blue-50/60',
    border: 'border-blue-200',
    text: 'text-blue-800',
    icon: Layers,
  },
  {
    key: 'outcome',
    label_zh: '结果圈',
    label_en: 'Outcome',
    bg: 'bg-emerald-50/60',
    border: 'border-emerald-200',
    text: 'text-emerald-800',
    icon: ArrowRight,
  },
];

// 灯色严重度（保留供未来扩展用，演示版按"最多即最严重"简化推断）
// const SEVERITY: Record<LightColor, number> = {
//   GREEN: 0, YELLOW: 1, RED: 2, BLACK: 3,
// };

// 从每域的 light_distribution 推导"当前主灯色"（取最严重的非 0 灯色；全 0 = 未知）
function pickWorstColor(dist: Record<LightColor, number>): Color {
  let worst: LightColor = 'GREEN';
  let worstCnt = -1;
  (Object.keys(dist) as LightColor[]).forEach((c) => {
    if (dist[c] > worstCnt) {
      worstCnt = dist[c];
      worst = c;
    }
  });
  if (worstCnt <= 0) {
    // 全 0 = 暂无信号（GREEN 兜底）
    return 'GREEN';
  }
  // 数量最多的颜色即最严重主色（演示简化版；真实场景可结合 risk_ratio）
  return worst;
}

export interface FourCirclePanelProps {
  /** 12 域卡片数据（来自 /domains/domains/dashboard） */
  cards: DomainDashboardCard[];
  /** 数据完整度 0-1（< 0.6 触发数据断点 alert） */
  completeness?: number;
}

/**
 * 四圈因果驱动视图：
 * - 顶部 alert 互斥：数据断点优先，约束圈封顶次之
 * - 4 圈从左到右：约束 → 间接 → 直接 → 结果
 * - 每圈内列出该圈所有域 + 当前主灯色徽章
 */
export function FourCirclePanel({ cards, completeness }: FourCirclePanelProps) {
  // 按 ring 分组
  const grouped = useMemo(() => {
    const m: Record<string, DomainDashboardCard[]> = {
      constraint: [], indirect: [], direct: [], outcome: [],
    };
    cards.forEach((c) => m[c.ring]?.push(c));
    return m;
  }, [cards]);

  // 数据断点检测（< 60%）
  const hasDataBreakpoint =
    typeof completeness === 'number' && completeness < 0.6;

  // 约束圈封顶检测：完整度 ≥ 60% 且 D11/D12 任一为黑灯
  const hasConstraintCeiling = useMemo(() => {
    if (hasDataBreakpoint) return false; // 数据断点优先
    const constraint = grouped.constraint ?? [];
    return constraint.some(
      (d) => pickWorstColor(d.light_distribution) === 'BLACK'
    );
  }, [grouped, hasDataBreakpoint]);

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 space-y-3">
      {/* 顶部 alert：互斥显示 */}
      {hasDataBreakpoint ? (
        <div className="flex items-start gap-2 px-3 py-2 bg-amber-50 border border-amber-300 rounded-md text-sm text-amber-900">
          <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0 text-amber-600" />
          <div>
            <div className="font-semibold">数据断点：本对象数据完整度不足</div>
            <div className="text-2xs mt-0.5">
              完整度 {(completeness! * 100).toFixed(0)}% &lt; 60%，按架构方案 §6.5 规则，不判灯，需补数
            </div>
          </div>
        </div>
      ) : hasConstraintCeiling ? (
        <div className="flex items-start gap-2 px-3 py-2 bg-rose-50 border border-rose-300 rounded-md text-sm text-rose-900">
          <ShieldAlert className="h-4 w-4 mt-0.5 shrink-0 text-rose-600" />
          <div>
            <div className="font-semibold">约束圈黑灯封顶原则生效</div>
            <div className="text-2xs mt-0.5">
              D11 合规边界 / D12 战略对齐 存在黑灯，综合健康度封顶为黑灯
            </div>
          </div>
        </div>
      ) : null}

      {/* 4 圈横向布局 */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
        {RING_ORDER.map((ring) => {
          const items = grouped[ring.key] ?? [];
          const RingIcon = ring.icon;
          return (
            <div
              key={ring.key}
              className={`rounded-md border ${ring.border} ${ring.bg} p-3`}
            >
              <div className="flex items-center gap-1.5 mb-2">
                <RingIcon className={`h-4 w-4 ${ring.text}`} />
                <span className={`text-sm font-semibold ${ring.text}`}>
                  {ring.label_zh}
                </span>
                <span className="text-2xs text-slate-500 ml-auto">
                  {items.length} 域
                </span>
              </div>
              <div className="space-y-1.5">
                {items.length === 0 ? (
                  <div className="text-2xs text-slate-400">（空）</div>
                ) : (
                  items.map((d) => {
                    const color = pickWorstColor(d.light_distribution);
                    const sub = d.subitems?.[0]; // 如 D2-ENT
                    return (
                      <div
                        key={d.code}
                        className="flex items-center justify-between gap-2 px-2 py-1 bg-white/70 border border-slate-200/60 rounded"
                      >
                        <div className="min-w-0 flex-1">
                          <div className="text-2xs font-mono text-slate-500">
                            {d.code}
                            {sub && (
                              <span className="ml-1 px-1 py-0 bg-amber-50 text-amber-700 border border-amber-200 rounded text-[10px]">
                                {sub}
                              </span>
                            )}
                          </div>
                          <div className="text-xs text-slate-800 truncate">
                            {d.name_zh}
                          </div>
                        </div>
                        <ColorBadge color={color} size="sm" showIcon={false} />
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* 底部流向说明 */}
      <div className="flex items-center justify-center gap-1.5 text-2xs text-slate-500 pt-1 border-t border-slate-100">
        <span>因果流向：</span>
        <span className="font-medium text-slate-700">约束圈</span>
        <ArrowRight className="h-3 w-3" />
        <span className="font-medium text-slate-700">间接驱动圈</span>
        <ArrowRight className="h-3 w-3" />
        <span className="font-medium text-slate-700">直接驱动圈</span>
        <ArrowRight className="h-3 w-3" />
        <span className="font-medium text-slate-700">结果圈</span>
      </div>
    </div>
  );
}

export default FourCirclePanel;
