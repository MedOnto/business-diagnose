import { useQuery } from '@tanstack/react-query';
import { ArrowUpRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Modal } from '@/components/Modal';
import { ColorBadge } from '@/components/ColorBadge';
import { StatusBadge } from '@/components/StatusBadge';
import { Skeleton } from '@/components/Skeleton';
import { api } from '@/services/api';
import { useAuthStore } from '@/store/authStore';
import type { Color, DiagnosticCase } from '@/types';

const COLOR_SEVERITY: Record<Color, number> = {
  GREEN: 0,
  YELLOW: 1,
  RED: 2,
  BLACK: 3,
};

export function CasePreview({ card, onClose }: { card: DiagnosticCase; onClose: () => void }) {
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const { data, isPending, isError, refetch } = useQuery({
    queryKey: ['cases', 'detail', card.id],
    queryFn: () => api.cases.get(card.id),
  });
  const report = useQuery({
    queryKey: ['cases', 'report', card.id],
    queryFn: () => api.cases.reportSections(card.id),
    enabled: Boolean(data),
  });
  const path = `/cases/${card.id}`;
  const findings = report.data?.sections.cross_domain.data?.items ?? [];
  const signals = data?.signals ?? [];
  const worstSignalColor = signals.length
    ? signals.reduce<Color>((max, s) => (COLOR_SEVERITY[s.color] > COLOR_SEVERITY[max] ? s.color : max), signals[0].color)
    : undefined;
  const canAppeal = data?.status === 'PUBLISHED' && hasPermission('case:appeal');
  const canApprove = (data?.status === 'APPROVAL_PENDING' || (data?.workflow?.state ?? card.workflow_state) === 'APPROVAL_PENDING')
    && hasPermission('plan:approve');

  return (
    <Modal drawer title={card.case_code || card.id} description="诊断卡预览" onClose={onClose}>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={data?.status ?? card.status} />
          <ColorBadge color={card.color ?? worstSignalColor} size="sm" />
          <Link data-modal-focus to={path} className="ml-auto inline-flex items-center gap-1 text-sm font-medium text-accent hover:underline">
            查看完整详情 <ArrowUpRight size={14} aria-hidden />
          </Link>
        </div>
        {isPending && <Skeleton lines={4} />}
        {isError && <button type="button" className="text-sm text-rose-700 hover:underline" onClick={() => void refetch()}>加载失败，重试</button>}
        {data && (
          <>
            <section>
              <h3 className="mb-2 text-sm font-semibold text-slate-900">域信号</h3>
              {signals.length ? (
                <ul className="surface-card divide-y divide-subtle">
                  {signals.map((signal) => (
                    <li key={signal.id} className="flex items-center justify-between gap-3 px-3 py-2">
                      <span className="text-sm text-slate-700">{signal.domain}</span>
                      <ColorBadge color={signal.color} size="sm" />
                    </li>
                  ))}
                </ul>
              ) : <p className="text-sm text-slate-500">暂无域信号</p>}
            </section>
            <section>
              <h3 className="mb-2 text-sm font-semibold text-slate-900">跨域发现</h3>
              {report.isPending ? <Skeleton lines={2} /> : report.isError ? (
                <p className="text-sm text-slate-500">暂时无法加载跨域发现</p>
              ) : findings.length ? (
                <ul className="space-y-2">
                  {findings.map((finding) => (
                    <li key={finding.id} className="surface-card p-3 text-sm text-slate-700">
                      {finding.hypothesis || finding.finding_type || '跨域发现'}{' '}
                      {finding.domains.length > 0 && <span className="text-xs text-slate-500">{finding.domains.join(' · ')}</span>}
                    </li>
                  ))}
                </ul>
              ) : <p className="text-sm text-slate-500">暂无跨域发现</p>}
            </section>
            {(canAppeal || canApprove) && <div className="flex gap-2 border-t border-subtle pt-4">
              {canAppeal && <Link className="rounded-md border border-subtle px-3 py-1.5 text-sm text-accent hover:bg-panel" to={`${path}?action=appeal`}>提交申诉</Link>}
              {canApprove && <Link className="rounded-md bg-accent px-3 py-1.5 text-sm text-white" to={`${path}?action=approve`}>处理审批</Link>}
            </div>}
          </>
        )}
      </div>
    </Modal>
  );
}
