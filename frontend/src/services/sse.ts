// 集团业务诊断系统 - SSE 流式订阅
// 使用原生 EventSource；token 通过 query 传递（EventSource 不支持自定义 header）
import { useEffect, useRef, useState } from 'react';
import type { SSEEvent } from '@/types';

// handlers 回调签名
export interface SSEHandlers<T = unknown> {
  onEvent: (evt: SSEEvent<T>) => void;
  onOpen?: () => void;
  onError?: (err: Event) => void;
}

// 返回的控制器：调用 close 终止订阅
export interface SSEController {
  close: () => void;
}

// 指数退避重连：1s, 2s, 4s, 8s, 16s, 30s（最大），最多 10 次
const MAX_RETRIES = 10;
const INITIAL_DELAY_MS = 1_000;
const MAX_DELAY_MS = 30_000;

function computeBackoffDelay(attempt: number): number {
  // 第 attempt 次重试：2^(attempt-1) 秒，上限 30s
  const delay = INITIAL_DELAY_MS * Math.pow(2, attempt - 1);
  return Math.min(delay, MAX_DELAY_MS);
}

/**
 * 创建 SSE 订阅
 * @param url 完整 URL（含 token query）
 * @param handlers 事件回调
 */
export function createSSE<T = unknown>(
  url: string,
  handlers: SSEHandlers<T>
): SSEController {
  let es: EventSource | null = null;
  let retryCount = 0;
  let retryTimer: ReturnType<typeof setTimeout> | null = null;
  let closed = false;

  const connect = () => {
    if (closed) return;
    es = new EventSource(url);

    es.onopen = () => {
      // 连接成功，重置重试计数
      retryCount = 0;
      handlers.onOpen?.();
    };

    // 后端约定使用 'message' 事件名推送 SSEEvent
    es.onmessage = (ev: MessageEvent) => {
      try {
        const parsed = JSON.parse(ev.data) as SSEEvent<T>;
        handlers.onEvent(parsed);
      } catch {
        // 非 JSON 报文：包装为通用事件
        handlers.onEvent({
          eventType: 'message',
          summary: ev.data as unknown as T,
        });
      }
    };

    es.onerror = (err: Event) => {
      handlers.onError?.(err);
      // EventSource 在错误后会自动重连；但若 readyState 为 CLOSED，则需手动重连
      if (es?.readyState === EventSource.CLOSED) {
        if (retryCount >= MAX_RETRIES) {
          // 超出最大重试次数，停止
          return;
        }
        retryCount += 1;
        const delay = computeBackoffDelay(retryCount);
        retryTimer = setTimeout(() => {
          connect();
        }, delay);
      }
    };
  };

  connect();

  return {
    close: () => {
      closed = true;
      if (retryTimer) {
        clearTimeout(retryTimer);
        retryTimer = null;
      }
      if (es) {
        es.close();
        es = null;
      }
    },
  };
}

// ===== React Hook：useSSE =====

export type SSEStatus = 'connecting' | 'open' | 'error' | 'closed';

export interface UseSSEReturn<T = unknown> {
  status: SSEStatus;
  events: SSEEvent<T>[];
  close: () => void;
}

/**
 * React Hook：订阅 SSE 流
 * 组件卸载时自动 close
 * @param url 完整 URL（含 token query），传 null/空字符串时不订阅
 */
export function useSSE<T = unknown>(url: string | null | undefined): UseSSEReturn<T> {
  const [status, setStatus] = useState<SSEStatus>('connecting');
  const [events, setEvents] = useState<SSEEvent<T>[]>([]);
  const controllerRef = useRef<SSEController | null>(null);

  useEffect(() => {
    if (!url) {
      setStatus('closed');
      return;
    }

    setStatus('connecting');

    const controller = createSSE<T>(url, {
      onEvent: (evt) => {
        setEvents((prev) => [...prev, evt]);
      },
      onOpen: () => {
        setStatus('open');
      },
      onError: () => {
        setStatus('error');
      },
    });

    controllerRef.current = controller;

    return () => {
      controller.close();
      controllerRef.current = null;
    };
  }, [url]);

  return {
    status,
    events,
    close: () => {
      controllerRef.current?.close();
      setStatus('closed');
    },
  };
}
