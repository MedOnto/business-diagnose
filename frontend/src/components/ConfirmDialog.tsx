import { useEffect, useState, type ReactNode } from 'react';
import { Modal } from './Modal';

export interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description?: ReactNode;
  confirmText?: string;
  cancelText?: string;
  /** 高危：红色按钮 */
  danger?: boolean;
  /** 必须填写原因（高危动作兜底审计） */
  requireReason?: boolean;
  reasonPlaceholder?: string;
  reasonMinLength?: number;
  loading?: boolean;
  onConfirm: (reason: string) => void | Promise<void>;
  onCancel: () => void;
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmText = '确认',
  cancelText = '取消',
  danger = false,
  requireReason = false,
  reasonPlaceholder = '请填写原因（必填，审计可追溯）',
  reasonMinLength = 5,
  loading = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  return (
    <Modal title={title} open={open} onClose={onCancel} busy={loading}>
      <ConfirmForm {...{ open, description, confirmText, cancelText, danger, requireReason,
        reasonPlaceholder, reasonMinLength, loading, onConfirm, onCancel }} />
    </Modal>
  );
}

function ConfirmForm({
  open, description, confirmText, cancelText, danger, requireReason, reasonPlaceholder,
  reasonMinLength, loading, onConfirm, onCancel,
}: Required<Omit<ConfirmDialogProps, 'title' | 'description'>> & { description?: ReactNode }) {
  const [reason, setReason] = useState('');
  useEffect(() => {
    if (open) setReason('');
  }, [open]);

  return (
    <form className="space-y-4" onSubmit={(event) => {
      event.preventDefault();
      if (!loading && (!requireReason || reason.trim().length >= reasonMinLength)) {
        void Promise.resolve().then(() => onConfirm(reason.trim())).catch(() => {});
      }
    }}>
      {description && <div className="text-sm leading-relaxed text-slate-600">{description}</div>}
      {requireReason && (
        <label className="block space-y-1 text-sm text-slate-700">
          <span>操作原因（至少 {reasonMinLength} 个字符）</span>
          <input data-modal-focus required minLength={reasonMinLength} value={reason} onChange={(e) => setReason(e.target.value)}
            placeholder={reasonPlaceholder} className="w-full rounded-md border border-subtle px-3 py-2" />
        </label>
      )}
      <div className="flex justify-end gap-2">
        <button type="button" data-modal-focus={!requireReason && danger ? '' : undefined} onClick={onCancel} disabled={loading}
          className="rounded-md border border-subtle px-3 py-1.5 text-sm hover:bg-slate-50"> {cancelText} </button>
        <button type="submit" data-modal-focus={!requireReason && !danger ? '' : undefined} disabled={loading || (requireReason && reason.trim().length < reasonMinLength)}
          className={`rounded-md px-3 py-1.5 text-sm text-white disabled:opacity-50 ${danger ? 'bg-rose-700' : 'bg-accent'}`}>
          {loading ? '处理中…' : confirmText}
        </button>
      </div>
    </form>
  );
}

export default ConfirmDialog;
