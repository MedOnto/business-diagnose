// 集团业务诊断 - 灯色徽章组件（4 色 + 处置标签叠加）
// 4 种基础灯色：GREEN/YELLOW/RED/BLACK（架构硬约束 §2.1 #2）
// 处置标签：P0/P1/P2/FOCUS/RISK/VETO_ABS 6 种，可叠加在任意灯色上
// 向后兼容：仅传 color 时保持原 4 色样式
// 容错：color 为 null/undefined/未知时显示灰底「未知」
import { memo } from 'react';
import {
  CheckCircle,
  AlertCircle,
  AlertTriangle,
  XCircle,
  HelpCircle,
  type LucideIcon,
} from 'lucide-react';
import type { Color, DispositionTag } from '@/types';

export interface ColorBadgeProps {
  /** 兼容 null / 未知字符串（兜底显示「未知」） */
  color: Color | string | null | undefined;
  /** 处置标签叠加（顺序展示，1~6 个） */
  tags?: DispositionTag[];
  size?: 'sm' | 'md' | 'lg';
  showIcon?: boolean;
  showLabel?: boolean;
}

interface ColorConfig {
  container: string;
  icon: LucideIcon;
  label: string;
}

const COLOR_CONFIG: Record<Color, ColorConfig> = {
  GREEN: {
    container: 'bg-green-100 text-green-700 ring-green-200',
    icon: CheckCircle,
    label: '绿',
  },
  YELLOW: {
    container: 'bg-yellow-100 text-yellow-700 ring-yellow-200',
    icon: AlertCircle,
    label: '黄',
  },
  RED: {
    container: 'bg-red-100 text-red-700 ring-red-200',
    icon: AlertTriangle,
    label: '红',
  },
  BLACK: {
    container: 'bg-slate-800 text-white ring-slate-900',
    icon: XCircle,
    label: '黑',
  },
};

const UNKNOWN_CONFIG: ColorConfig = {
  container: 'bg-slate-100 text-slate-500 ring-slate-200',
  icon: HelpCircle,
  label: '未知',
};

// 6 种处置标签样式（角标：与基础灯色明确分层）
const TAG_CONFIG: Record<DispositionTag, { container: string; label: string }> = {
  P0: {
    container: 'bg-red-700 text-white ring-red-800',
    label: 'P0',
  },
  P1: {
    container: 'bg-orange-500 text-white ring-orange-600',
    label: 'P1',
  },
  P2: {
    container: 'bg-amber-200 text-amber-900 ring-amber-300',
    label: 'P2',
  },
  FOCUS: {
    container: 'bg-blue-500 text-white ring-blue-600',
    label: '关注',
  },
  RISK: {
    container: 'bg-amber-500 text-white ring-amber-600',
    label: '风险',
  },
  VETO_ABS: {
    container: 'bg-red-900 text-white ring-red-950 ring-1 ring-red-400',
    label: '一票否决',
  },
};

const SIZE_CLASS: Record<
  NonNullable<ColorBadgeProps['size']>,
  { wrapper: string; icon: string; tag: string }
> = {
  sm: { wrapper: 'text-xs px-2 py-0.5', icon: 'h-3 w-3', tag: 'text-2xs px-1 py-0' },
  md: { wrapper: 'text-sm px-2.5 py-1', icon: 'h-3.5 w-3.5', tag: 'text-2xs px-1.5 py-0.5' },
  lg: { wrapper: 'text-base px-3 py-1.5', icon: 'h-4 w-4', tag: 'text-xs px-2 py-0.5' },
};

// 灯色徽章
export const ColorBadge = memo(function ColorBadge({
  color,
  tags,
  size = 'md',
  showIcon = true,
  showLabel = true,
}: ColorBadgeProps) {
  // 容错：color 为 null/undefined/未知值 → 显示「未知」灰徽章
  const config =
    color && (color in COLOR_CONFIG)
      ? COLOR_CONFIG[color as Color]
      : UNKNOWN_CONFIG;
  const sizeClass = SIZE_CLASS[size];
  const Icon = config.icon;

  return (
    <span className="inline-flex items-center gap-1 flex-wrap">
      <span
        className={`inline-flex items-center gap-1 ring-1 ring-inset rounded-full font-medium ${config.container} ${sizeClass.wrapper}`}
      >
        {showIcon && (showLabel ? <span className="size-1.5 rounded-full bg-current" aria-hidden /> : <Icon className={sizeClass.icon} />)}
        {showLabel && <span>{config.label}</span>}
      </span>
      {tags && tags.length > 0
        ? tags.map((tag) => {
            const tc = TAG_CONFIG[tag];
            if (!tc) return null;
            return (
              <span
                key={tag}
                className={`inline-flex items-center ring-1 ring-inset rounded font-medium ${tc.container} ${sizeClass.tag}`}
                title={tc.label}
              >
                {tc.label}
              </span>
            );
          })
        : null}
    </span>
  );
});

export default ColorBadge;
