import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { CheckCircle2, XCircle, AlertTriangle, Info, X } from 'lucide-react';

export type ToastType = 'success' | 'error' | 'warning' | 'info';

interface Toast {
  id: string;
  message: string;
  type: ToastType;
}

interface ToastContextValue {
  showToast: (message: string, type?: ToastType) => void;
}

const ToastContext = createContext<ToastContextValue>({
  showToast: () => {},
});

// 模块级 ref：让 api.ts（非 React 环境）也能弹 toast
let globalShowToast: ((message: string, type?: ToastType) => void) | null = null;

/** 在 axios 拦截器等非 React 代码中调用 */
export function showToast(message: string, type: ToastType = 'info'): void {
  globalShowToast?.(message, type);
}

/** 在 React 组件中调用 */
export function useToast(): ToastContextValue {
  return useContext(ToastContext);
}

const ICONS: Record<ToastType, typeof CheckCircle2> = {
  success: CheckCircle2,
  error: XCircle,
  warning: AlertTriangle,
  info: Info,
};

const COLORS: Record<ToastType, string> = {
  success: 'bg-emerald-50 border-emerald-200 text-emerald-800',
  error: 'bg-rose-50 border-rose-200 text-rose-800',
  warning: 'bg-amber-50 border-amber-200 text-amber-800',
  info: 'bg-blue-50 border-blue-200 text-blue-800',
};

export function ToastProvider({ children }: { children: ReactNode }): ReactNode {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const recentRef = useRef<Map<string, number>>(new Map());

  const show = useCallback((message: string, type: ToastType = 'info') => {
    // 去重：同 message+type 5s 内只弹一次，防止 401 重定向连续 toast 风暴
    const key = `${type}:${message}`;
    const now = Date.now();
    const last = recentRef.current.get(key) ?? 0;
    if (now - last < 5000) return;
    recentRef.current.set(key, now);

    const id = `t-${now}-${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev, { id, message, type }]);
  }, []);

  useEffect(() => {
    globalShowToast = show;
    return () => {
      globalShowToast = null;
    };
  }, [show]);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  return (
    <ToastContext.Provider value={{ showToast: show }}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed inset-x-3 top-16 z-[90] ml-auto flex max-w-sm flex-col gap-2 sm:left-auto sm:right-4"
      >
        <AnimatePresence initial={false}>
          {toasts.map((toast) => <ToastItem key={toast.id} toast={toast} onDismiss={dismiss} />)}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
}

function ToastItem({ toast, onDismiss }: { toast: Toast; onDismiss: (id: string) => void }) {
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const remaining = useRef(3000);
  const reduced = useReducedMotion();
  const Icon = ICONS[toast.type];

  useEffect(() => {
    if (hovered || focused) return;
    const started = performance.now();
    const timer = window.setTimeout(() => onDismiss(toast.id), remaining.current);
    return () => {
      window.clearTimeout(timer);
      remaining.current = Math.max(0, remaining.current - (performance.now() - started));
    };
  }, [hovered, focused, onDismiss, toast.id]);

  return (
    <motion.div
      layout={reduced ? false : 'position'}
      initial={reduced ? false : { opacity: 0, y: -8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: reduced ? 0 : -6 }}
      transition={{ duration: reduced ? 0 : 0.16 }}
      onPointerEnter={() => setHovered(true)}
      onPointerLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)}
      onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false); }}
      className={`pointer-events-auto flex items-center gap-3 rounded-xl border px-3 py-2.5 shadow-card ${COLORS[toast.type]}`}
    >
      <Icon className="size-4 shrink-0" aria-hidden />
      <span className="flex-1 break-words text-sm">{toast.message}</span>
      <button type="button" onClick={() => onDismiss(toast.id)} className="shrink-0 rounded p-1 opacity-65 hover:opacity-100" aria-label="关闭通知">
        <X size={14} aria-hidden />
      </button>
    </motion.div>
  );
}

export default ToastProvider;
