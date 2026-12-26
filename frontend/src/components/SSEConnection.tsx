// 集团业务诊断 - SSE 连接状态指示器 + Hook 包装
// 内部使用 useSSE hook，支持 render props 模式
import { memo, useEffect, useRef, type ReactNode } from 'react';
import { useSSE, type SSEStatus } from '@/services/sse';
import type { SSEEvent } from '@/types';

export interface SSEConnectionProps {
  url: string;
  onEvent?: (evt: SSEEvent) => void;
  children?: (status: SSEStatus, events: SSEEvent[]) => ReactNode;
}

// 状态徽章配置
const STATUS_CONFIG: Record<
  SSEStatus,
  { dot: string; text: string; wrapper: string; pulse?: boolean }
> = {
  connecting: {
    dot: 'bg-yellow-400',
    text: '连接中...',
    wrapper: 'bg-yellow-50 text-yellow-700 border-yellow-200',
    pulse: true,
  },
  open: {
    dot: 'bg-green-500',
    text: '已连接',
    wrapper: 'bg-green-50 text-green-700 border-green-200',
  },
  error: {
    dot: 'bg-red-500',
    text: '连接失败，重试中...',
    wrapper: 'bg-red-50 text-red-700 border-red-200',
  },
  closed: {
    dot: 'bg-slate-400',
    text: '已断开',
    wrapper: 'bg-slate-50 text-slate-600 border-slate-200',
  },
};

// SSE 连接状态指示器
export const SSEConnection = memo(function SSEConnection({
  url,
  onEvent,
  children,
}: SSEConnectionProps) {
  const { status, events } = useSSE(url);

  // 仅在 events 数量增加时回调最新事件，避免重复触发
  const lastCountRef = useRef(0);
  useEffect(() => {
    if (!onEvent) return;
    if (events.length > lastCountRef.current) {
      const latest = events[events.length - 1];
      if (latest) onEvent(latest);
    }
    lastCountRef.current = events.length;
  }, [events, onEvent]);

  const config = STATUS_CONFIG[status];

  // 渲染状态徽章
  const badge = (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 text-xs border rounded-full ${config.wrapper}`}
    >
      <span className="relative flex h-2 w-2">
        {config.pulse && (
          <span
            className={`absolute inline-flex h-full w-full rounded-full opacity-75 animate-ping ${config.dot}`}
          />
        )}
        <span className={`relative inline-flex rounded-full h-2 w-2 ${config.dot}`} />
      </span>
      <span>{config.text}</span>
    </span>
  );

  // 支持 render props 模式
  if (typeof children === 'function') {
    return (
      <>
        {badge}
        {children(status, events)}
      </>
    );
  }

  return badge;
});
