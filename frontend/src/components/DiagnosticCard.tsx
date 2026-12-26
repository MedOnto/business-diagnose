// 集团业务诊断 - 八段式诊断卡组件
// 头部 / 主体快照 / 信号汇总 / 跨域发现 / 响应级别 / 操作按钮 / SLA / 底部
import { memo, useMemo, type MouseEvent } from 'react';
import {
  AlertTriangle,
  Clock,
  FileText,
  Gavel,
  Megaphone,
  ShieldAlert,
} from 'lucide-react';
import type {
  Color,
  CrossDomainFinding,
  DiagnosticCase,
  DiagnosticSignal,
  ResponseLevel,
} from '@/types';
import { useAuthStore } from '@/store/authStore';
import { ColorBadge } from './ColorBadge';
import type { DispositionTag } from '@/types';

export interface DiagnosticCardProps {
  case: DiagnosticCase;
  signals?: DiagnosticSignal[];
  findings?: CrossDomainFinding[];
  compact?: boolean;
  onClick?: () => void;
  dispositionTags?: DispositionTag[];
}

// 灯色严重度排序
const COLOR_SEVERITY: Record<Color, number> = {
  GREEN: 0,
  YELLOW: 1,
  RED: 2,
  BLACK: 3,
};

// 响应级别样式
const RESPONSE_LEVEL_STYLES: Record<NonNullable<ResponseLevel>, string> = {
  P0: 'bg-red-100 text-red-700 border-red-200',
  P1: 'bg-yellow-100 text-yellow-700 border-yellow-200',
  P2: 'bg-blue-100 text-blue-700 border-blue-200',
};

// 从 signals 中推导最严重的灯色
function deriveCaseColor(signals: DiagnosticSignal[] | undefined): Color | undefined {
  if (!signals || signals.length === 0) return undefined;
  return signals.reduce<Color>((max, s) => {
    return COLOR_SEVERITY[s.color] > COLOR_SEVERITY[max] ? s.color : max;
  }, signals[0].color);
}

// 从 signals 中推导最严重的响应级别
function deriveResponseLevel(
  signals: DiagnosticSignal[] | undefined
): ResponseLevel {
  if (!signals || signals.length === 0) return null;
  const levels = signals
    .map((s) => s.response_level)
    .filter((l): l is NonNullable<ResponseLevel> => l !== null && l !== undefined);
  if (levels.length === 0) return null;
  // P0 > P1 > P2
  if (levels.includes('P0')) return 'P0';
  if (levels.includes('P1')) return 'P1';
  return 'P2';
}

// 安全读取 case 上可能存在的扩展字段
function readExtraField<T extends string>(
  obj: DiagnosticCase,
  key: string
): T | undefined {
  if (typeof obj !== 'object' || obj === null) return undefined;
  if (key in obj) {
    return (obj as unknown as Record<string, unknown>)[key] as T | undefined;
  }
  return undefined;
}

// 计算 SLA 剩余
function computeSlaRemaining(deadline: string): { text: string; overdue: boolean } {
  const target = new Date(deadline).getTime();
  if (Number.isNaN(target)) return { text: '—', overdue: false };
  const now = Date.now();
  const diff = target - now;
  if (diff <= 0) return { text: '已超时', overdue: true };
  const hours = Math.floor(diff / (1000 * 60 * 60));
  if (hours >= 24) {
    const days = Math.floor(hours / 24);
    return { text: `剩余 ${days} 天`, overdue: false };
  }
  if (hours > 0) return { text: `剩余 ${hours} 小时`, overdue: false };
  const minutes = Math.floor(diff / (1000 * 60));
  return { text: `剩余 ${minutes} 分钟`, overdue: false };
}

// 状态徽章样式
function statusBadgeClass(status: string): string {
  if (status === 'CLOSED') return 'bg-slate-100 text-slate-600 border-slate-200';
  if (status === 'PUBLISHED') return 'bg-blue-50 text-blue-700 border-blue-200';
  if (status === 'ESCALATED') return 'bg-red-50 text-red-700 border-red-200';
  if (status === 'DRAFT') return 'bg-slate-50 text-slate-500 border-slate-200';
  return 'bg-yellow-50 text-yellow-700 border-yellow-200';
}

// 八段式诊断卡
export const DiagnosticCard = memo(function DiagnosticCard({
  case: caseData,
  signals,
  findings,
  compact = false,
  onClick,
  dispositionTags,
}: DiagnosticCardProps) {
  const hasPermission = useAuthStore((s) => s.hasPermission);

  // 推导灯色 / 响应级别 / 信号分组
  const caseColor = useMemo(() => signals?.length ? deriveCaseColor(signals) : caseData.color ?? undefined, [signals, caseData.color]);
  const responseLevel = useMemo(() => deriveResponseLevel(signals), [signals]);
  const signalsByDomain = useMemo(() => {
    if (!signals || signals.length === 0) return new Map<string, DiagnosticSignal[]>();
    const map = new Map<string, DiagnosticSignal[]>();
    for (const s of signals) {
      const list = map.get(s.domain) ?? [];
      list.push(s);
      map.set(s.domain, list);
    }
    return map;
  }, [signals]);

  // SLA 倒计时（case 上可能挂载 sla_deadline）
  const slaDeadline = readExtraField<string>(caseData, 'sla_deadline');
  const sla = useMemo(() => {
    if (!slaDeadline) return null;
    return computeSlaRemaining(slaDeadline);
  }, [slaDeadline]);

  // 操作按钮显隐
  const canViewEvidence = hasPermission('case:read_own') || hasPermission('case:read');
  const canPublish =
    (caseData.status === 'DRAFT' || caseData.status === 'DIAGNOSED') &&
    hasPermission('case:publish');
  const canAppeal =
    (caseData.status === 'PUBLISHED' ||
      caseData.status === 'FEEDBACK_PENDING' ||
      caseData.status === 'APPROVAL_PENDING') &&
    hasPermission('case:appeal');

  // 阻止操作按钮的点击冒泡到卡片 onClick
  const stopPropagation = (e: MouseEvent) => e.stopPropagation();

  return (
    <div
      role={onClick ? 'button' : undefined}
      tabIndex={onClick ? 0 : undefined}
      onClick={onClick}
      aria-label={onClick ? `预览诊断卡 ${caseData.case_code || caseData.id}` : undefined}
      onKeyDown={onClick ? (event) => {
        if (event.target === event.currentTarget && (event.key === 'Enter' || event.key === ' ')) {
          event.preventDefault();
          onClick();
        }
      } : undefined}
      className="surface-card p-4 hover:border-slate-300 hover:shadow-md motion-safe:transition-[box-shadow,border-color] cursor-pointer"
    >
      {/* 1. 头部：case_code + 状态徽章 + 灯色 ColorBadge */}
      <div className="flex items-center justify-between gap-2 mb-3 flex-wrap">
        <div className="flex items-center gap-2">
          <FileText className="h-4 w-4 text-slate-500" />
          <span className="font-mono text-sm text-slate-700">
            {caseData.case_code ?? caseData.id}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span
            className={`text-xs px-2 py-0.5 border rounded-full ${statusBadgeClass(caseData.status)}`}
          >
            {caseData.status}
          </span>
          {caseColor && (
            <ColorBadge color={caseColor} tags={dispositionTags} size="sm" />
          )}
        </div>
      </div>

      {/* 2. 主体快照：subject_id + period + run_id */}
      <div className="text-xs text-slate-500 grid grid-cols-2 gap-x-4 gap-y-1 mb-3">
        <div className="flex gap-1">
          <span className="text-slate-400">subject:</span>
          <span className="text-slate-600 font-mono truncate">{caseData.subject_id}</span>
        </div>
        <div className="flex gap-1">
          <span className="text-slate-400">run:</span>
          <span className="text-slate-600 font-mono truncate">{caseData.run_id}</span>
        </div>
        {(() => {
          const period = readExtraField<string>(caseData, 'period');
          return period ? (
            <div className="flex gap-1">
              <span className="text-slate-400">period:</span>
              <span className="text-slate-600 font-mono">{period}</span>
            </div>
          ) : null;
        })()}
      </div>

      {/* 3. 信号汇总：按 domain 分组（compact 模式也显示） */}
      {signalsByDomain.size > 0 && (
        <div className="mb-3 border-t border-slate-100 pt-3">
          <div className="text-xs text-slate-500 mb-2">
            {'证据包'} · {signals?.length ?? 0}
          </div>
          <div className="space-y-2">
            {Array.from(signalsByDomain.entries()).map(([domain, list]) => (
              <div key={domain}>
                <div className="text-2xs text-slate-400 mb-1">{domain}</div>
                <div className="flex flex-wrap gap-1.5">
                  {list.map((s) => (
                    <div
                      key={s.id}
                      className="inline-flex items-center gap-1.5 bg-slate-50 border border-slate-200 rounded-md px-2 py-1"
                    >
                      <ColorBadge color={s.color} size="sm" showLabel={false} />
                      {s.classification && (
                        <span className="text-xs text-slate-600">{s.classification}</span>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* compact 模式只显示前 3 段 */}
      {!compact && (
        <>
          {/* 4. 跨域发现 */}
          {findings && findings.length > 0 && (
            <div className="mb-3 border-t border-slate-100 pt-3">
              <div className="text-xs text-slate-500 mb-2">跨域发现 · {findings.length}</div>
              <div className="space-y-2">
                {findings.map((f) => (
                  <div key={f.id} className="bg-slate-50 rounded-md p-2">
                    <div className="text-sm text-slate-700 mb-1">
                      {f.hypothesis ?? f.finding_type ?? f.id}
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="flex-1 h-1.5 bg-slate-200 rounded-full overflow-hidden">
                        <div
                          className="h-full bg-blue-500 rounded-full transition-all"
                          style={{ width: `${Math.min(100, Math.max(0, f.confidence))}%` }}
                        />
                      </div>
                      <span className="text-xs text-slate-500 tabular-nums">
                        {f.confidence.toFixed(1)}%
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* 5. 响应级别 */}
          {responseLevel && (
            <div className="mb-3 border-t border-slate-100 pt-3 flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-slate-500" />
              <span className="text-xs text-slate-500">响应级别</span>
              <span
                className={`text-xs px-2 py-0.5 border rounded-full font-medium ${
                  RESPONSE_LEVEL_STYLES[responseLevel]
                }`}
              >
                {responseLevel}
              </span>
            </div>
          )}

          {/* 6. 操作按钮 */}
          {(canViewEvidence || canPublish || canAppeal) && (
            <div
              className="mb-3 border-t border-slate-100 pt-3 flex items-center gap-2 flex-wrap"
              onClick={stopPropagation}
            >
              {canViewEvidence && (
                <button
                  type="button"
                  className="inline-flex items-center gap-1 text-xs text-slate-600 bg-white border border-slate-200 rounded-md px-2 py-1 hover:bg-slate-50 transition"
                >
                  <FileText className="h-3 w-3" />
                  证据包
                </button>
              )}
              {canPublish && (
                <button
                  type="button"
                  className="inline-flex items-center gap-1 text-xs text-white bg-blue-500 border border-blue-500 rounded-md px-2 py-1 hover:bg-blue-600 transition"
                >
                  <Megaphone className="h-3 w-3" />
                  发布
                </button>
              )}
              {canAppeal && (
                <button
                  type="button"
                  className="inline-flex items-center gap-1 text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-md px-2 py-1 hover:bg-amber-100 transition"
                >
                  <Gavel className="h-3 w-3" />
                  申诉
                </button>
              )}
            </div>
          )}

          {/* 7. SLA 倒计时 */}
          {sla && (
            <div className="mb-3 border-t border-slate-100 pt-3 flex items-center gap-2">
              {sla.overdue ? (
                <ShieldAlert className="h-4 w-4 text-red-500" />
              ) : (
                <Clock className="h-4 w-4 text-slate-500" />
              )}
              <span
                className={`text-xs ${
                  sla.overdue ? 'text-red-600 font-medium' : 'text-slate-600'
                }`}
              >
                SLA {sla.text}
              </span>
            </div>
          )}
        </>
      )}

      {/* 8. 底部：created_at + updated_at */}
      <div className="border-t border-slate-100 pt-2 flex items-center justify-between text-2xs text-slate-400">
        <span>
          创建时间:{' '}
          {caseData.created_at ? new Date(caseData.created_at).toLocaleString() : '—'}
        </span>
        <span>
          更新时间:{' '}
          {caseData.updated_at ? new Date(caseData.updated_at).toLocaleString() : '—'}
        </span>
      </div>
    </div>
  );
});
