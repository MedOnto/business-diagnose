import { useRef, type ReactNode } from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { X } from 'lucide-react';

export function Modal({ title, description, open = true, onClose, children, wide, drawer, busy }: {
  title: ReactNode;
  description?: ReactNode;
  open?: boolean;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
  drawer?: boolean;
  busy?: boolean;
}) {
  const returnFocus = useRef<HTMLElement | null>(null);
  const content = useRef<HTMLDivElement>(null);
  return (
    <Dialog.Root open={open} onOpenChange={(next) => { if (!next && !busy) onClose(); }}>
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-overlay fixed inset-0 z-[70] bg-slate-950/35 backdrop-blur-[2px]" />
        <Dialog.Content
          ref={content}
          onOpenAutoFocus={(event) => {
            returnFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
            const initial = content.current?.querySelector<HTMLElement>('[data-modal-focus]');
            if (initial) { event.preventDefault(); initial.focus(); }
          }}
          onCloseAutoFocus={(event) => {
            if (returnFocus.current?.isConnected) {
              event.preventDefault();
              returnFocus.current.focus();
            }
          }}
          className={`dialog-surface fixed z-[71] flex min-h-0 flex-col bg-card shadow-xl outline-none ${drawer
            ? 'dialog-drawer inset-y-0 right-0 w-full max-w-xl border-l border-subtle'
            : `left-1/2 top-1/2 max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] -translate-x-1/2 -translate-y-1/2 rounded-xl border border-subtle ${wide ? 'max-w-3xl' : 'max-w-lg'}`}`}
        >
          <div className="flex items-start justify-between gap-3 border-b border-subtle px-5 py-4">
            <div>
              <Dialog.Title className="font-semibold text-slate-950">{title}</Dialog.Title>
              <Dialog.Description className={description ? 'mt-1 text-sm text-slate-500' : 'sr-only'}>
                {description ?? '对话框'}
              </Dialog.Description>
            </div>
            <Dialog.Close aria-label="关闭" disabled={busy} className="rounded-md p-1 text-slate-500 hover:bg-slate-100 disabled:opacity-40"><X size={18} /></Dialog.Close>
          </div>
          <div className="min-h-0 overflow-auto p-5">{children}</div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
