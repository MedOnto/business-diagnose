// 集团业务诊断 - 字段行（提案 §4.6）
// 用途：详情页/证据包的 key-value 展示
// 关键：
//   1) value 为空（null/undefined/''）自动隐藏，不显示空行
//   2) boolean 自动转「是 / 否」
//   3) 自定义 render（如 ColorBadge、StatusBadge）可通过 children 传入
import { memo, type ReactNode } from 'react';

export interface FieldRowProps {
  /** 字段名（左侧 label） */
  label: string;
  /** 字段值；为空时整行不渲染 */
  value?: string | number | boolean | null | undefined;
  /** label 列宽，默认 w-28 (7rem) */
  labelWidthClass?: string;
  /** 自定义渲染（如徽章、链接）；不传则按 value 简单展示 */
  children?: ReactNode;
}

/** 检查 value 是否"空"（不渲染） */
function isEmpty(v: FieldRowProps['value']): boolean {
  return v === undefined || v === null || v === '';
}

/** 简单值展示（处理 boolean） */
function renderValue(v: NonNullable<FieldRowProps['value']>): string {
  return typeof v === 'boolean' ? (v ? '是' : '否') : String(v);
}

export const FieldRow = memo(function FieldRow({
  label,
  value,
  labelWidthClass = 'w-28',
  children,
}: FieldRowProps) {
  // 优先用 children 渲染；否则按 value 渲染
  if (children === undefined) {
    if (isEmpty(value)) return null;
  }

  return (
    <div className="flex items-start gap-3 py-1 text-sm">
      <span className={`text-slate-500 ${labelWidthClass} shrink-0`}>{label}</span>
      <span className="text-slate-800 break-all min-w-0 flex-1">
        {children !== undefined ? children : renderValue(value!)}
      </span>
    </div>
  );
});

export default FieldRow;
