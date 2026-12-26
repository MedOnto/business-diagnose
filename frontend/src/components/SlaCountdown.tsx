// SLA 倒计时组件（C3 阶段 2026-07-25 招待费聚焦）
// 根据 due_at 显示剩余时间，按阈值染色：
//   - 绿色：> 24h
//   - 黄色：≤ 24h（即将到期）
//   - 红色：< 0（已超时）
// 自动每 30s 刷新。
import { useEffect, useState } from 'react';

export interface SlaCountdownProps {
  dueAt: string | null | undefined;
  size?: 'sm' | 'md';
  prefix?: string;
  showIcon?: boolean;
}

interface RemainingInfo {
  isOverdue: boolean;
  totalMs: number;
  days: number;
  hours: number;
  minutes: number;
  label: string;
  level: 'normal' | 'warning' | 'overdue';
}

function calcRemaining(dueAt: string | null | undefined, now: number): RemainingInfo | null {
  if (!dueAt) return null;
  const dueMs = Date.parse(dueAt);
  if (Number.isNaN(dueMs)) return null;
  const diff = dueMs - now;
  const isOverdue = diff < 0;
  const abs = Math.abs(diff);
  const days = Math.floor(abs / 86_400_000);
  const hours = Math.floor((abs % 86_400_000) / 3_600_000);
  const minutes = Math.floor((abs % 3_600_000) / 60_000);
  const level: RemainingInfo['level'] = isOverdue
    ? 'overdue'
    : diff <= 24 * 3_600_000
      ? 'warning'
      : 'normal';
  let label: string;
  if (isOverdue) {
    label = days > 0 ? `超时 ${days}天${hours}小时` : hours > 0 ? `超时 ${hours}小时${minutes}分` : `超时 ${minutes}分钟`;
  } else {
    label = days > 0 ? `剩 ${days}天${hours}小时` : hours > 0 ? `剩 ${hours}小时${minutes}分` : `剩 ${minutes}分钟`;
  }
  return { isOverdue, totalMs: diff, days, hours, minutes, label, level };
}

const LEVEL_CLASS: Record<RemainingInfo['level'], string> = {
  normal: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  warning: 'bg-amber-50 text-amber-700 border-amber-200',
  overdue: 'bg-rose-50 text-rose-700 border-rose-200',
};

const LEVEL_ICON: Record<RemainingInfo['level'], string> = {
  normal: '✓',
  warning: '⚠',
  overdue: '✕',
};

const SIZE_CLASS: Record<NonNullable<SlaCountdownProps['size']>, string> = {
  sm: 'text-2xs px-1.5 py-0.5',
  md: 'text-xs px-2 py-0.5',
};

export function SlaCountdown({
  dueAt,
  size = 'sm',
  prefix,
  showIcon = true,
}: SlaCountdownProps) {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(timer);
  }, []);

  const info = calcRemaining(dueAt, now);
  if (!info) {
    return (
      <span className="text-2xs text-slate-400">
        {prefix ?? ''}无 SLA
      </span>
    );
  }

  return (
    <span
      className={`inline-flex items-center tabular-nums gap-1 rounded border font-medium ${LEVEL_CLASS[info.level]} ${SIZE_CLASS[size]}`}
      title={`截止时间: ${dueAt}`}
    >
      {showIcon && <span aria-hidden>{LEVEL_ICON[info.level]}</span>}
      <span>
        {prefix}
        {info.label}
      </span>
    </span>
  );
}

export default SlaCountdown;
