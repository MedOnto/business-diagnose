// 集团业务诊断 - 证据包展开面板
// 默认折叠，点击展开显示 5 个区块（架构师 11.4）
import { memo, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  ChevronDown,
  ChevronRight,
  ClipboardCopy,
  FileText,
  History,
  ShieldAlert,
  Tag,
} from 'lucide-react';
import type { CaseEvidence, Evidence, Provenance } from '@/types';
import { ColorBadge } from './ColorBadge';
import { FieldRow } from './FieldRow';

export interface EvidencePanelProps {
  evidence: CaseEvidence;
  defaultExpanded?: boolean;
}

// 复制文本到剪贴板
function copyToClipboard(text: string): void {
  if (typeof navigator === 'undefined' || !navigator.clipboard) return;
  void navigator.clipboard.writeText(text);
}

// 证据项
function EvidenceItem({ item, index }: { item: Evidence; index: number }) {
  return (
    <div className="border border-slate-200 rounded-md p-3 bg-slate-50">
      <div className="text-xs text-slate-500 mb-1">#{index + 1}</div>
      <FieldRow label="metricId" value={item.metricId} />
      <FieldRow label="snapshotId" value={item.snapshotId} />
      <FieldRow label="ruleId" value={item.ruleId} />
      <FieldRow label="clause" value={item.clause} />
    </div>
  );
}

// Provenance 区块
function ProvenanceBlock({ provenance }: { provenance: Provenance }) {
  return (
    <div className="space-y-0.5">
      <FieldRow label="diagnosticRunId" value={provenance.diagnosticRunId} />
      <FieldRow label="orgSnapshotId" value={provenance.orgSnapshotId} />
      <FieldRow label="dataCutoff" value={provenance.dataCutoff} />
      <FieldRow label="modelVersion" value={provenance.modelVersion} />
    </div>
  );
}

// 证据包面板
export const EvidencePanel = memo(function EvidencePanel({
  evidence,
  defaultExpanded = false,
}: EvidencePanelProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);

  const { result, evidence: evidenceList, provenance, humanReviewRequired, traceId } = evidence;
  const evidenceCount = evidenceList.length;

  // 折叠态：摘要
  const summary = (
    <button
      type="button"
      onClick={() => setExpanded((v) => !v)}
      className="w-full flex items-center gap-2 text-left"
    >
      {expanded ? (
        <ChevronDown className="h-4 w-4 text-slate-500" />
      ) : (
        <ChevronRight className="h-4 w-4 text-slate-500" />
      )}
      <ColorBadge color={result.level} size="sm" showLabel />
      <span className="text-sm text-slate-600">
        {evidenceCount} 项证据{humanReviewRequired ? ' · ' : ''}
      </span>
      {humanReviewRequired && (
        <span className="inline-flex items-center gap-1 text-xs text-red-700 bg-red-50 border border-red-200 rounded-full px-2 py-0.5">
          <ShieldAlert className="h-3 w-3" />
          需人审
        </span>
      )}
    </button>
  );

  return (
    <div className="border border-slate-200 rounded-lg bg-white">
      <div className="px-4 py-3 border-b border-slate-100">{summary}</div>
      <AnimatePresence initial={false}>
        {expanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2, ease: 'easeInOut' }}
            className="overflow-hidden"
          >
            <div className="px-4 py-3 space-y-4">
              {/* 1. Result 区块 */}
              <section>
                <div className="flex items-center gap-2 text-sm font-medium text-slate-700 mb-2">
                  <Tag className="h-4 w-4 text-slate-500" />
                  Result
                </div>
                <div className="pl-6 space-y-0.5">
                  <FieldRow label="level">
                    <ColorBadge color={result.level} size="sm" />
                  </FieldRow>
                  <FieldRow label="classification" value={result.classification} />
                </div>
              </section>

              {/* 2. Evidence 列表 */}
              <section>
                <div className="flex items-center gap-2 text-sm font-medium text-slate-700 mb-2">
                  <FileText className="h-4 w-4 text-slate-500" />
                  Evidence
                  <span className="text-xs text-slate-400">（{evidenceCount}）</span>
                </div>
                <div className="pl-6 grid grid-cols-1 gap-2">
                  {evidenceList.length === 0 ? (
                    <div className="text-sm text-slate-400">暂无证据</div>
                  ) : (
                    evidenceList.map((item, idx) => (
                      <EvidenceItem key={item.snapshotId ?? item.ruleId ?? idx} item={item} index={idx} />
                    ))
                  )}
                </div>
              </section>

              {/* 3. Provenance */}
              <section>
                <div className="flex items-center gap-2 text-sm font-medium text-slate-700 mb-2">
                  <History className="h-4 w-4 text-slate-500" />
                  Provenance
                </div>
                <div className="pl-6">
                  <ProvenanceBlock provenance={provenance} />
                </div>
              </section>

              {/* 4. humanReviewRequired */}
              {humanReviewRequired && (
                <section>
                  <div className="flex items-center gap-2 px-3 py-2 bg-red-50 border border-red-200 rounded-md">
                    <ShieldAlert className="h-4 w-4 text-red-600" />
                    <span className="text-sm text-red-700 font-medium">需人审</span>
                    <span className="text-xs text-red-600">该证据需要人工复核</span>
                  </div>
                </section>
              )}

              {/* 5. traceId */}
              {traceId && (
                <section>
                  <div className="flex items-center gap-2 text-sm font-medium text-slate-700 mb-2">
                    <span className="text-slate-500">traceId</span>
                  </div>
                  <div className="pl-6 flex items-center gap-2">
                    <code className="text-xs bg-slate-100 px-2 py-1 rounded font-mono text-slate-700 break-all">
                      {traceId}
                    </code>
                    <button
                      type="button"
                      onClick={() => copyToClipboard(traceId)}
                      className="inline-flex items-center justify-center h-7 w-7 text-slate-500 hover:text-slate-700 hover:bg-slate-100 rounded transition"
                      title="复制"
                    >
                      <ClipboardCopy className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </section>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
});
