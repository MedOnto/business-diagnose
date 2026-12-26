// 集团业务诊断 - 八段报告视图（v3.2 · 诊断卡详情"报告" Tab）
// 段落：数据采集摘要 / 规则命中详情 / 跨域关联 / 根因假设 /
//      历史对比 / 改进建议 / 风险预警 / 沉淀索引
import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertOctagon,
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  Clock,
  Database,
  FileSearch,
  Gauge,
  GitBranch,
  History,
  Lightbulb,
  ListChecks,
  RefreshCw,
  ShieldAlert,
  Target,
} from 'lucide-react';
import { api } from '@/services/api';
import { ColorBadge } from '@/components/ColorBadge';
import { Skeleton } from '@/components/Skeleton';
import { showToast } from '@/components/Toast';
import type {
  CaseReportSections,
  ReportCrossDomainItem,
  ReportImprovementItem,
  ReportAuditRef,
  ReportRootCauseItem,
  ReportRuleHitDomain,
  SectionStatus,
} from '@/types';

// 段落配置
interface SectionDef {
  key: keyof CaseReportSections['sections'];
  title_zh: string;
  desc_zh: string;
  icon: React.ComponentType<{ className?: string }>;
}

const SECTIONS: SectionDef[] = [
  { key: 'data_collection', title_zh: '数据采集摘要', desc_zh: '期间 / 快照 / 批 / 质量', icon: Database },
  { key: 'rule_hits', title_zh: '规则命中详情', desc_zh: '按域聚合', icon: FileSearch },
  { key: 'cross_domain', title_zh: '跨域关联', desc_zh: '多域协同', icon: GitBranch },
  { key: 'root_cause', title_zh: '根因假设', desc_zh: '按置信度排序', icon: Target },
  { key: 'historical_compare', title_zh: '历史对比', desc_zh: '近 3 期', icon: History },
  { key: 'improvement_suggest', title_zh: '改进建议', desc_zh: 'P0/P1/P2 优先级', icon: Lightbulb },
  { key: 'risk_alert', title_zh: '风险预警', desc_zh: '红黑灯 + 约束封顶', icon: ShieldAlert },
  { key: 'audit_index', title_zh: '审计索引', desc_zh: '审计轨迹入口', icon: ShieldAlert },
];

// 段状态映射样式
const STATUS_STYLE: Record<SectionStatus, { dot: string; badge: string; label: string }> = {
  ok: { dot: 'bg-emerald-500', badge: 'bg-emerald-50 text-emerald-700 border-emerald-200', label: 'OK' },
  empty: { dot: 'bg-slate-300', badge: 'bg-slate-50 text-slate-600 border-slate-200', label: '空' },
  warning: { dot: 'bg-amber-500', badge: 'bg-amber-50 text-amber-700 border-amber-200', label: '注意' },
  critical: { dot: 'bg-rose-500', badge: 'bg-rose-50 text-rose-700 border-rose-200', label: '严重' },
};

// 优先级样式
const PRIORITY_STYLE: Record<string, string> = {
  P0: 'bg-red-600 text-white border-red-700',
  P1: 'bg-orange-500 text-white border-orange-600',
  P2: 'bg-amber-200 text-amber-900 border-amber-300',
  P3: 'bg-slate-100 text-slate-700 border-slate-200',
};

// 风险等级样式
const ALERT_LEVEL_STYLE: Record<string, { badge: string; icon: React.ComponentType<{ className?: string }> }> = {
  INFO: { badge: 'bg-slate-50 text-slate-600 border-slate-200', icon: Activity },
  LOW: { badge: 'bg-blue-50 text-blue-700 border-blue-200', icon: Activity },
  MEDIUM: { badge: 'bg-amber-50 text-amber-700 border-amber-200', icon: AlertTriangle },
  HIGH: { badge: 'bg-rose-50 text-rose-700 border-rose-200', icon: AlertOctagon },
  CRITICAL: { badge: 'bg-rose-100 text-rose-800 border-rose-300', icon: ShieldAlert },
};

export interface ReportSectionViewProps {
  caseId: string;
}

export function ReportSectionView({ caseId }: ReportSectionViewProps) {
  const [data, setData] = useState<CaseReportSections | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>(() => {
    // 默认全展开
    const init: Record<string, boolean> = {};
    SECTIONS.forEach((s) => { init[s.key] = true; });
    return init;
  });

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const d = await api.cases.reportSections(caseId);
      setData(d);
    } catch (e) {
      const msg = e instanceof Error ? e.message : '加载八段报告失败';
      setError(msg);
      showToast(msg, 'error');
    } finally {
      setLoading(false);
    }
  }, [caseId]);

  useEffect(() => { void fetchData(); }, [fetchData]);

  const toggle = useCallback((key: string) => {
    setExpanded((prev) => ({ ...prev, [key]: !prev[key] }));
  }, []);

  // 4 动作占位
  const handleAction = useCallback((action: string, label: string) => {
    showToast(`【占位】${action}：${label}（业务待接入）`, 'info');
  }, []);

  if (loading && !data) {
    return (
      <div className="space-y-3">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} variant="card" height={120} />
        ))}
      </div>
    );
  }
  if (error && !data) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50/50 p-4 text-sm text-rose-700">
        {error}
      </div>
    );
  }
  if (!data) return null;

  return (
    <div className="space-y-3">
      {/* 顶部：期间 + 刷新 + 4 动作占位 */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-white rounded-lg border border-slate-200 px-3 py-2 shadow-sm">
        <div className="flex items-center gap-2">
          <Gauge className="h-4 w-4 text-blue-600" />
          <span className="text-sm font-semibold text-slate-800">八段报告</span>
          <span className="text-2xs text-slate-500">
            期间 {data.period || '—'} · 生成 {new Date(data.generated_at).toLocaleString()}
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => void fetchData()}
            disabled={loading}
            className="inline-flex items-center gap-1 px-2 py-1 text-2xs text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded transition disabled:opacity-50"
          >
            <RefreshCw className={`h-3 w-3 ${loading ? 'animate-spin' : ''}`} /> 刷新
          </button>
          <span className="text-slate-300">|</span>
          <button
            type="button"
            onClick={() => handleAction('export_pdf', '导出 PDF')}
            className="inline-flex items-center gap-1 px-2 py-1 text-2xs text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded transition"
          >
            导出 PDF
          </button>
          <button
            type="button"
            onClick={() => handleAction('export_docx', '导出 Word')}
            className="inline-flex items-center gap-1 px-2 py-1 text-2xs text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded transition"
          >
            导出 Word
          </button>
          <button
            type="button"
            onClick={() => handleAction('share', '分享链接')}
            className="inline-flex items-center gap-1 px-2 py-1 text-2xs text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded transition"
          >
            分享
          </button>
          <button
            type="button"
            onClick={() => handleAction('subscribe', '订阅变更通知')}
            className="inline-flex items-center gap-1 px-2 py-1 text-2xs text-blue-600 hover:text-blue-800 hover:bg-blue-50 rounded transition"
          >
            订阅
          </button>
        </div>
      </div>

      {SECTIONS.map((sec) => {
        const sectionData = data.sections[sec.key];
        const status = sectionData.status;
        const statusStyle = STATUS_STYLE[status] ?? STATUS_STYLE.empty;
        const isOpen = expanded[sec.key] ?? true;
        const Icon = sec.icon;
        return (
          <div
            key={sec.key}
            className="bg-white rounded-lg border border-slate-200 shadow-sm overflow-hidden"
          >
            <button
              type="button"
              onClick={() => toggle(sec.key)}
              className="w-full flex items-center justify-between gap-2 px-3 py-2 hover:bg-slate-50 transition"
            >
              <div className="flex items-center gap-2 flex-1 min-w-0">
                {isOpen ? <ChevronDown className="h-4 w-4 text-slate-400 shrink-0" /> : <ChevronRight className="h-4 w-4 text-slate-400 shrink-0" />}
                <Icon className="h-4 w-4 text-blue-600 shrink-0" />
                <span className="text-sm font-semibold text-slate-800">{sec.title_zh}</span>
                <span className="text-2xs text-slate-500 truncate">· {sec.desc_zh}</span>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <span className={`inline-flex items-center gap-1 px-1.5 py-0.5 text-2xs border rounded ${statusStyle.badge}`}>
                  <span className={`inline-block h-1.5 w-1.5 rounded-full ${statusStyle.dot}`} />
                  {statusStyle.label}
                </span>
              </div>
            </button>
            {isOpen && (
              <div className="px-3 py-2 border-t border-slate-100 bg-slate-50/30">
                <SectionBody sectionKey={sec.key} data={sectionData.data} onAction={handleAction} />
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

// ============================================================
// 段体渲染
// ============================================================

interface SectionBodyProps {
  sectionKey: keyof CaseReportSections['sections'];
  data: unknown;
  onAction: (action: string, label: string) => void;
}

function SectionBody({ sectionKey, data, onAction }: SectionBodyProps) {
  switch (sectionKey) {
    case 'data_collection': return <DataCollectionBody data={data as never} />;
    case 'rule_hits': return <RuleHitsBody data={data as never} onAction={onAction} />;
    case 'cross_domain': return <CrossDomainBody data={data as never} onAction={onAction} />;
    case 'root_cause': return <RootCauseBody data={data as never} onAction={onAction} />;
    case 'historical_compare': return <HistoricalBody data={data as never} />;
    case 'improvement_suggest': return <ImprovementBody data={data as never} onAction={onAction} />;
    case 'risk_alert': return <RiskAlertBody data={data as never} />;
    case 'audit_index': return <AuditIndexBody data={data as never} />;
    default: return null;
  }
}

// §1
function DataCollectionBody({ data }: { data: { snapshot_count: number; source_batch_count: number; period_coverage_pct: number; run_status: string | null; model_version: string | null; started_at: string | null; completed_at: string | null; period: string } }) {
  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-xs">
      <Field label="期间" value={data.period || '—'} />
      <Field label="运行状态" value={data.run_status || '—'} />
      <Field label="模型版本" value={data.model_version || '—'} mono />
      <Field label="快照数" value={String(data.snapshot_count)} />
      <Field label="数据批" value={String(data.source_batch_count)} />
      <Field label="期间覆盖度" value={`${(data.period_coverage_pct ?? 0).toFixed(1)}%`} />
      <Field label="开始时间" value={data.started_at ? new Date(data.started_at).toLocaleString() : '—'} />
      <Field label="完成时间" value={data.completed_at ? new Date(data.completed_at).toLocaleString() : '—'} />
    </div>
  );
}

// §2
function RuleHitsBody({ data, onAction }: { data: { total_signals: number; total_rule_executions: number; by_domain: ReportRuleHitDomain[] }; onAction: (a: string, l: string) => void }) {
  if (data.by_domain.length === 0) {
    return <Empty text="本卡无规则命中信号" />;
  }
  return (
    <div>
      <div className="flex items-center gap-3 text-2xs text-slate-500 mb-2">
        <span>总信号 <strong className="text-slate-800">{data.total_signals}</strong></span>
        <span>规则执行 <strong className="text-slate-800">{data.total_rule_executions}</strong></span>
        <span>域数 <strong className="text-slate-800">{data.by_domain.length}</strong></span>
      </div>
      <div className="space-y-1.5">
        {data.by_domain.map((d) => (
          <div key={d.domain} className="flex items-center gap-2 px-2 py-1.5 bg-white border border-slate-200 rounded">
            <span className="text-2xs font-mono text-slate-500 w-12">{d.domain}</span>
            <span className="text-xs text-slate-700 flex-1">信号 {d.signal_count}</span>
            {d.classifications.slice(0, 2).map((c) => (
              <span key={c} className="text-2xs px-1.5 py-0.5 bg-slate-100 text-slate-600 rounded">{c}</span>
            ))}
            <ColorBadge color={d.max_color} size="sm" showIcon={false} />
            <button
              type="button"
              onClick={() => onAction('drill_rule', `${d.domain} 域规则详情`)}
              className="text-2xs text-blue-600 hover:underline shrink-0"
            >
              详情
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

// §3
function CrossDomainBody({ data, onAction }: { data: { count: number; items: ReportCrossDomainItem[] }; onAction: (a: string, l: string) => void }) {
  if (data.count === 0) return <Empty text="本卡无跨域关联" />;
  return (
    <div className="space-y-1.5">
      {data.items.map((it) => (
        <div key={it.id} className="px-2 py-1.5 bg-white border border-slate-200 rounded">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-2xs font-mono text-slate-500">{it.id}</span>
            {it.finding_type && (
              <span className="text-2xs px-1.5 py-0.5 bg-indigo-50 text-indigo-700 border border-indigo-200 rounded">{it.finding_type}</span>
            )}
            {it.lag && <span className="text-2xs text-slate-500">{it.lag}</span>}
            {typeof it.confidence === 'number' && (
              <span className="text-2xs text-slate-500">置信度 <strong className="text-slate-800">{(it.confidence * 100).toFixed(0)}%</strong></span>
            )}
            <button
              type="button"
              onClick={() => onAction('drill_finding', it.id ?? '')}
              className="ml-auto text-2xs text-blue-600 hover:underline"
            >
              详情
            </button>
          </div>
          <div className="text-xs text-slate-800 mt-1">{it.hypothesis || '—'}</div>
          {it.domains.length > 0 && (
            <div className="flex items-center gap-1 mt-1 flex-wrap">
              <span className="text-2xs text-slate-500">涉及域：</span>
              {it.domains.map((dom) => (
                <span key={dom} className="text-2xs px-1.5 py-0.5 bg-blue-50 text-blue-700 border border-blue-200 rounded font-mono">{dom}</span>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

// §4
function RootCauseBody({ data, onAction }: { data: { count: number; items: ReportRootCauseItem[] }; onAction: (a: string, l: string) => void }) {
  if (data.count === 0) return <Empty text="本卡无根因假设" />;
  return (
    <div className="space-y-1.5">
      {data.items.map((it, idx) => (
        <div key={idx} className="flex items-start gap-2 px-2 py-1.5 bg-white border border-slate-200 rounded">
          <div className="text-2xs font-mono text-slate-500 shrink-0 w-8">#{idx + 1}</div>
          <div className="flex-1 min-w-0">
            <div className="text-xs text-slate-800">{it.statement || '—'}</div>
            <div className="flex items-center gap-2 mt-0.5 text-2xs text-slate-500">
              {typeof it.confidence === 'number' && (
                <span>置信度 <strong className="text-slate-800">{(it.confidence * 100).toFixed(0)}%</strong></span>
              )}
              {it.lag && <span>{it.lag}</span>}
            </div>
          </div>
          {it.source_finding_id && (
            <button
              type="button"
              onClick={() => onAction('drill_finding', it.source_finding_id ?? '')}
              className="text-2xs text-blue-600 hover:underline shrink-0"
            >
              溯源
            </button>
          )}
        </div>
      ))}
    </div>
  );
}

// §5
function HistoricalBody({ data }: { data: { current_color: string | null; history: Array<{ period: string; color: string | null }> } }) {
  if (data.history.length === 0) return <Empty text="本主体无历史可比对" />;
  return (
    <div>
      <div className="flex items-center gap-2 mb-2">
        <span className="text-2xs text-slate-500">本期</span>
        <ColorBadge color={data.current_color as never} size="sm" showLabel={false} />
      </div>
      <div className="space-y-1.5">
        {data.history.map((h) => (
          <div key={h.period} className="flex items-center gap-2 px-2 py-1.5 bg-white border border-slate-200 rounded">
            <Clock className="h-3 w-3 text-slate-400 shrink-0" />
            <span className="text-2xs font-mono text-slate-500 w-20">{h.period}</span>
            <ColorBadge color={h.color as never} size="sm" showIcon={false} showLabel={true} />
          </div>
        ))}
      </div>
    </div>
  );
}

// §6
function ImprovementBody({ data, onAction }: { data: { count: number; items: ReportImprovementItem[] }; onAction: (a: string, l: string) => void }) {
  if (data.count === 0) return <Empty text="暂无改进建议" />;
  return (
    <div className="space-y-1.5">
      {data.items.map((it, idx) => {
        const style = PRIORITY_STYLE[it.priority] ?? PRIORITY_STYLE.P3;
        return (
          <div key={idx} className="flex items-center gap-2 px-2 py-1.5 bg-white border border-slate-200 rounded">
            <span className={`inline-flex items-center px-1.5 py-0.5 text-2xs font-mono border rounded shrink-0 ${style}`}>{it.priority}</span>
            <span className="text-2xs font-mono text-slate-500 shrink-0 w-12">{it.domain}</span>
            <span className="text-xs text-slate-800 flex-1">{it.action}</span>
            <button
              type="button"
              onClick={() => onAction('create_plan', it.action)}
              className="text-2xs text-blue-600 hover:underline shrink-0"
            >
              拟计划
            </button>
          </div>
        );
      })}
    </div>
  );
}

// §7
function RiskAlertBody({ data }: { data: { alert_count: number; items: Array<{ level: string; code: string; message: string }> } }) {
  if (data.alert_count === 0) return <Empty text="无风险预警" />;
  return (
    <div className="space-y-1.5">
      {data.items.map((it) => {
        const cfg = ALERT_LEVEL_STYLE[it.level] ?? ALERT_LEVEL_STYLE.INFO;
        const Icon = cfg.icon;
        return (
          <div key={it.code} className={`flex items-center gap-2 px-2 py-1.5 border rounded ${cfg.badge}`}>
            <Icon className="h-3.5 w-3.5 shrink-0" />
            <span className="text-2xs font-mono shrink-0 w-20">{it.code}</span>
            <span className="text-xs flex-1">{it.message}</span>
            <span className="text-2xs uppercase font-semibold shrink-0">{it.level}</span>
          </div>
        );
      })}
    </div>
  );
}

// §8
function AuditIndexBody({ data }: { data: { audit_recent: ReportAuditRef[] } }) {
  return (
    <div>
      <div className="flex items-center gap-1 text-2xs text-slate-500 mb-1">
        <ShieldAlert className="h-3 w-3" /> 最近审计（{data.audit_recent.length}）
      </div>
      {data.audit_recent.length === 0 ? (
        <Empty text="暂无审计" compact />
      ) : (
        <div className="space-y-1">
          {data.audit_recent.map((a) => (
            <div key={a.id} className="px-2 py-1 bg-white border border-slate-200 rounded text-xs">
              <div className="font-medium text-slate-800 truncate">
                {a.action || a.event_type || a.id}
              </div>
              <div className="text-2xs text-slate-500">
                {a.actor} {a.occurred_at && `· ${new Date(a.occurred_at).toLocaleString()}`}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ============================================================
// 工具
// ============================================================

function Field({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="px-2 py-1.5 bg-white border border-slate-200 rounded">
      <div className="text-2xs text-slate-500">{label}</div>
      <div className={`text-xs text-slate-800 ${mono ? 'font-mono' : ''} truncate`} title={value}>{value}</div>
    </div>
  );
}

function Empty({ text, compact = false }: { text: string; compact?: boolean }) {
  return (
    <div className={`flex items-center gap-1.5 text-2xs text-slate-400 ${compact ? '' : 'py-2'}`}>
      <ListChecks className="h-3 w-3" />
      {text}
    </div>
  );
}
