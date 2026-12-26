// 集团业务诊断 - 组件级错误态（提案 §4.1）
// 用途：useQuery 失败时的卡片级错误展示，含「重试」按钮
// 区别于 ErrorBoundary（整页兜底），本组件是组件级
import { memo } from 'react';
import { AlertOctagon, RefreshCw } from 'lucide-react';

export interface ErrorStateProps {
  /** 错误摘要（用户可见） */
  message?: string;
  /** 技术详情（默认折叠/小字呈现，仅做参考） */
  detail?: string;
  /** 重试回调；不传则不显示按钮 */
  onRetry?: () => void;
  /** 紧凑模式：减少 padding，用于表格/侧栏 */
  compact?: boolean;
}

export const ErrorState = memo(function ErrorState({
  message,
  detail,
  onRetry,
  compact = false,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className={`flex flex-col items-center justify-center text-center border border-rose-200 bg-rose-50 rounded-lg ${
        compact ? 'p-3' : 'p-6'
      }`}
    >
      <AlertOctagon
        className={`text-rose-500 ${compact ? 'h-5 w-5' : 'h-8 w-8'}`}
      />
      <div
        className={`mt-2 font-medium text-rose-700 ${
          compact ? 'text-xs' : 'text-sm'
        }`}
      >
        {message ?? '数据加载失败'}
      </div>
      {detail && !compact && (
        <div className="mt-1 text-2xs text-rose-600/80 max-w-md break-all">
          {detail}
        </div>
      )}
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className={`mt-3 inline-flex items-center gap-1.5 rounded-md border border-rose-300 bg-white text-rose-700 hover:bg-rose-100 transition ${
            compact ? 'px-2 py-1 text-2xs' : 'px-3 py-1.5 text-xs'
          }`}
        >
          <RefreshCw className={compact ? 'h-3 w-3' : 'h-3.5 w-3.5'} />
          重试
        </button>
      )}
    </div>
  );
});

export default ErrorState;
