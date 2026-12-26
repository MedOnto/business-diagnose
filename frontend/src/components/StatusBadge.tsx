// 集团业务诊断 - 统一状态徽章（提案 §3.6）
// 12 状态统一映射：覆盖 case / appeal / plan / workflow / knowledge / project
// 关键：未知状态 fallback 灰，不崩；可扩展 map
import { memo } from 'react';
import {
  AlertCircle,
  AlertOctagon,
  Archive,
  CheckCircle2,
  CircleDashed,
  CircleDot,
  Clock,
  Eye,
  FileCheck2,
  FileEdit,
  FileSearch,
  Inbox,
  Send,
  type LucideIcon,
} from 'lucide-react';

export interface StatusBadgeProps {
  status: string | null | undefined;
  size?: 'sm' | 'md';
  showIcon?: boolean;
  showLabel?: boolean;
}

interface StatusConfig {
  container: string;
  icon: LucideIcon;
  label: string;
}

// 12 个业务状态映射（覆盖核心流转）
const STATUS_CONFIG: Record<string, StatusConfig> = {
  // case 状态
  DRAFT:         { container: 'bg-slate-100 text-slate-600 ring-slate-200', icon: FileEdit, label: '草稿' },
  DATA_READY:    { container: 'bg-cyan-50 text-cyan-700 ring-cyan-200', icon: FileSearch, label: '数据就绪' },
  PUBLISHED:     { container: 'bg-emerald-50 text-emerald-700 ring-emerald-200', icon: CheckCircle2, label: '已发布' },
  // workflow 状态
  APPROVAL_PENDING: { container: 'bg-amber-50 text-amber-700 ring-amber-200', icon: Clock, label: '待审批' },
  IN_PROGRESS:   { container: 'bg-blue-50 text-blue-700 ring-blue-200', icon: CircleDot, label: '进行中' },
  REVIEW_PENDING:{ container: 'bg-purple-50 text-purple-700 ring-purple-200', icon: Eye, label: '待复核' },
  CLOSED:        { container: 'bg-slate-200 text-slate-700 ring-slate-300', icon: CheckCircle2, label: '已关闭' },
  ESCALATED:     { container: 'bg-rose-50 text-rose-700 ring-rose-200', icon: AlertOctagon, label: '已升级' },
  // appeal 状态
  APPEALED:      { container: 'bg-amber-50 text-amber-700 ring-amber-200', icon: Inbox, label: '已申诉' },
  REJECTED:      { container: 'bg-rose-50 text-rose-700 ring-rose-200', icon: AlertCircle, label: '已驳回' },
  // plan 状态
  PARTIAL:       { container: 'bg-indigo-50 text-indigo-700 ring-indigo-200', icon: AlertCircle, label: '部分完成' },
  UNRESOLVED:    { container: 'bg-rose-100 text-rose-800 ring-rose-300', icon: AlertOctagon, label: '未解决' },
  // project 状态
  ARCHIVED:      { container: 'bg-slate-50 text-slate-500 ring-slate-200', icon: Archive, label: '已归档' },
  // 通用
  PENDING:       { container: 'bg-amber-50 text-amber-700 ring-amber-200', icon: Clock, label: '待处理' },
  APPROVED:      { container: 'bg-emerald-50 text-emerald-700 ring-emerald-200', icon: CheckCircle2, label: '已批准' },
  SENT:          { container: 'bg-blue-50 text-blue-700 ring-blue-200', icon: Send, label: '已发送' },
  COMPLETED:     { container: 'bg-emerald-50 text-emerald-700 ring-emerald-200', icon: FileCheck2, label: '已完成' },
};

const UNKNOWN_CONFIG: StatusConfig = {
  container: 'bg-slate-50 text-slate-500 ring-slate-200',
  icon: CircleDashed,
  label: '未知',
};

const SIZE_CLASS: Record<
  NonNullable<StatusBadgeProps['size']>,
  { wrapper: string; icon: string }
> = {
  sm: { wrapper: 'text-2xs px-1.5 py-0.5', icon: 'h-3 w-3' },
  md: { wrapper: 'text-xs px-2 py-0.5', icon: 'h-3.5 w-3.5' },
};

export const StatusBadge = memo(function StatusBadge({
  status,
  size = 'md',
  showIcon = true,
  showLabel = true,
}: StatusBadgeProps) {
  const config = status ? STATUS_CONFIG[status] ?? UNKNOWN_CONFIG : UNKNOWN_CONFIG;
  const sizeClass = SIZE_CLASS[size];
  const Icon = config.icon;

  return (
    <span
      className={`inline-flex items-center gap-1 ring-1 ring-inset rounded-full font-medium whitespace-nowrap ${config.container} ${sizeClass.wrapper}`}
    >
      {showIcon && (showLabel ? <span className="size-1.5 rounded-full bg-current" aria-hidden /> : <Icon className={sizeClass.icon} />)}
      {showLabel && <span>{config.label}</span>}
    </span>
  );
});

export default StatusBadge;
