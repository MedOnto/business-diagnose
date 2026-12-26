import { Modal } from '@/components/Modal';
// AI 顾问通用对话框（v2 架构 2026-07-25）
// 输入自然语言 → 调用 LLM Skill → 展示草稿
// 草稿渲染由各 skill 专属的 DraftCard 组件完成（具名 slot）
import { useEffect, useState, type ReactNode } from 'react';
import { Bot, Loader2, Send } from 'lucide-react';

import { showToast } from '@/components/Toast';
import { api } from '@/services/api';
import type { AdvisorRequest, AdvisorResponse } from '@/types';

export interface AdvisorDialogProps {
  open: boolean;
  /** 唯一标识，关闭时清空输入 */
  skillKey: string;
  /** 顶部标题（中文） */
  title: string;
  /** 输入框 placeholder */
  placeholder: string;
  /** 输入框上方说明 */
  hint?: string;
  /** 必填的额外字段（run_id / case_id 等） */
  fixedExtra?: Record<string, string>;
  /** 后端 advisor 端点（api.advisor.* 字段名） */
  apiEndpoint: keyof typeof api.advisor;
  /** 后端 intent 字段 */
  intent: string;
  /** 草稿展示节点（接收 AdvisorResponse） */
  renderDraft: (resp: AdvisorResponse) => ReactNode;
  /** 关闭时回调 */
  onClose: () => void;
}

export function AdvisorDialog({
  open,
  skillKey,
  title,
  placeholder,
  hint,
  fixedExtra,
  apiEndpoint,
  intent,
  renderDraft,
  onClose,
}: AdvisorDialogProps) {
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [resp, setResp] = useState<AdvisorResponse | null>(null);
  useEffect(() => {
    if (open) {
      setInput('');
      setResp(null);
    }
  }, [open, skillKey]);

  const handleSubmit = async () => {
    const text = input.trim();
    if (!text) {
      showToast('请输入你的需求', 'warning');
      return;
    }
    setLoading(true);
    setResp(null);
    try {
      const payload: AdvisorRequest = {
        intent,
        user_input: text,
        ...(fixedExtra ?? {}),
      };
      const fn = api.advisor[apiEndpoint] as (p: AdvisorRequest) => Promise<AdvisorResponse>;
      const data = await fn(payload);
      setResp(data);
      if (!data.success) {
        showToast(data.error || 'AI 顾问调用失败', 'error');
      }
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : String(e);
      showToast(`调用失败：${msg}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <Modal open={open} title={title} description={hint} onClose={onClose} wide busy={loading}>
        {/* 输入区 */}
        <div className="px-4 py-3 border-b border-slate-200 bg-slate-50/50">
          <textarea
            data-modal-focus
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
                e.preventDefault();
                void handleSubmit();
              }
            }}
            placeholder={placeholder}
            rows={3}
            disabled={loading}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent resize-none disabled:bg-slate-100"
          />
          <div className="flex items-center justify-between mt-2">
            <span className="text-2xs text-slate-500">
              ⌘/Ctrl + Enter 发送
            </span>
            <button
              type="button"
              onClick={() => void handleSubmit()}
              disabled={loading || !input.trim()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm text-white bg-blue-600 hover:bg-blue-700 rounded-md transition disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {loading ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  生成中…
                </>
              ) : (
                <>
                  <Send className="h-3.5 w-3.5" />
                  让 AI 帮我想
                </>
              )}
            </button>
          </div>
        </div>

        {/* 草稿展示区 */}
        <div className="flex-1 overflow-y-auto px-4 py-4">
          {loading && (
            <div className="flex items-center justify-center py-12 text-slate-400 text-sm">
              <Loader2 className="h-4 w-4 animate-spin mr-2" />
              AI 正在生成草稿…
            </div>
          )}
          {!loading && resp && (
            <div className="space-y-3">
              {resp.explanation && (
                <div className="rounded-md bg-blue-50 border border-blue-100 px-3 py-2 text-sm text-slate-700 whitespace-pre-wrap">
                  {resp.explanation}
                </div>
              )}
              {renderDraft(resp)}
              <details className="text-2xs text-slate-400 mt-2">
                <summary className="cursor-pointer hover:text-slate-600">
                  原始响应 (trace_id: {resp.trace_id})
                </summary>
                <pre className="mt-1 p-2 bg-slate-50 rounded text-2xs overflow-x-auto">
                  {JSON.stringify(resp, null, 2)}
                </pre>
              </details>
            </div>
          )}
          {!loading && !resp && (
            <div className="flex flex-col items-center justify-center py-12 text-slate-400 text-sm">
              <Bot className="h-8 w-8 mb-2 opacity-50" />
              <p>请在上方输入你的需求</p>
              <p className="text-2xs mt-1">例如：监控华南区代表的招待费月异常</p>
            </div>
          )}
        </div>
    </Modal>
  );
}

export default AdvisorDialog;
