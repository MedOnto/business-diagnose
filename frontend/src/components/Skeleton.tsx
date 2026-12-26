// 集团业务诊断 - 骨架屏组件
// 使用 Tailwind animate-pulse + bg-slate-200 提供加载占位
import { memo } from 'react';

export interface SkeletonProps {
  variant?: 'text' | 'rect' | 'circle' | 'card';
  width?: string | number;
  height?: string | number;
  lines?: number; // variant=text 时，渲染多行
  className?: string;
}

// 将数值或字符串转换为 CSS 宽/高
function toSize(value: string | number | undefined, fallback: string): string {
  if (value === undefined || value === null) return fallback;
  if (typeof value === 'number') return `${value}px`;
  return value;
}

// 根据 variant 选择基础类名
function variantClass(variant: SkeletonProps['variant']): string {
  switch (variant) {
    case 'circle':
      return 'rounded-full';
    case 'rect':
      return 'rounded';
    case 'card':
      return 'rounded-lg';
    case 'text':
    default:
      return 'rounded';
  }
}

// 根据 variant 计算默认高度
function defaultHeight(variant: SkeletonProps['variant']): string {
  switch (variant) {
    case 'circle':
      return '1rem';
    case 'card':
      return '8rem';
    case 'text':
    case 'rect':
    default:
      return '1rem';
  }
}

// 单行骨架
function SkeletonLine({
  variant,
  width,
  height,
  className,
}: {
  variant: SkeletonProps['variant'];
  width?: string | number;
  height?: string | number;
  className?: string;
}) {
  const w = toSize(width, '100%');
  const h = toSize(height, defaultHeight(variant));
  return (
    <div
      className={`motion-safe:animate-pulse bg-slate-200 ${variantClass(variant)} ${className ?? ''}`}
      style={{ width: w, height: h }}
    />
  );
}

// 骨架屏组件：支持 text/rect/circle/card 四种 variant
export const Skeleton = memo(function Skeleton({
  variant = 'text',
  width,
  height,
  lines = 1,
  className,
}: SkeletonProps) {
  // text 多行渲染
  if (variant === 'text' && lines > 1) {
    return (
      <div className={`flex flex-col gap-2 ${className ?? ''}`}>
        {Array.from({ length: lines }).map((_, idx) => (
          <SkeletonLine
            key={idx}
            variant="text"
            // 最后一行稍短，模拟自然段落
            width={idx === lines - 1 ? '60%' : '100%'}
            height={height}
          />
        ))}
      </div>
    );
  }
  return <SkeletonLine variant={variant} width={width} height={height} className={className} />;
});

export function PageSkeleton() {
  return (
    <div className="space-y-6" role="status" aria-label="正在加载页面">
      <div className="space-y-3" aria-hidden="true">
        <Skeleton width={115} height={12} />
        <Skeleton width={220} height={28} />
      </div>
      <div className="grid gap-4 md:grid-cols-3" aria-hidden="true">
        {Array.from({ length: 3 }, (_, i) => (
          <div key={i} className="surface-card p-4"><Skeleton lines={3} /></div>
        ))}
      </div>
      <div className="surface-card p-4" aria-hidden="true"><Skeleton lines={6} /></div>
    </div>
  );
}
