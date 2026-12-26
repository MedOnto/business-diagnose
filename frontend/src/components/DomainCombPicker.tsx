// 12 域组合选择器 · v7.1 G-3 立项
// 业务说明：项目模板中心"域范围"字段的升级版。
// 原单选/单文本 → 4 圈 × 12 域可视化多选 + 落地状态高亮 + 组合预览。
// 业务来源：架构师方案 §5.2 / §12
import { useEffect, useMemo, useRef, useState } from 'react';
import { Check, CheckCircle2, Circle, Loader2, AlertTriangle, Grid3x3, Link2, ShieldCheck } from 'lucide-react';

export interface DomainMeta {
  code: string;
  name_zh: string;
  name_en: string;
  ring: 'outcome' | 'direct' | 'indirect' | 'constraint';
  ring_zh: string;
  ring_en: string;
  status: 'READY' | 'RESERVED';
  subitems: string[];
}

export interface DomainRing {
  key: string;
  label_zh: string;
  label_en: string;
  order: number;
}

/** v7.2 联动分析结果（来自 /domains/check-combo） */
export interface ComboCheckResult {
  codes: string[];
  ready: Array<{ code: string; rule_code: string; rule_name_zh: string; data_check: string }>;
  reserved: Array<{ code: string; fallback: string; governance_role: string }>;
  missing_data: string[];
  linked_rule_sets: string[];
  governance_required: boolean;
  summary: { ready_count: number; reserved_count: number; missing_count: number };
}

interface DomainCombPickerProps {
  /** 当前已选域 code 数组 */
  value: string[];
  /** 切换回调（无副作用，便于 wizard 双向绑定） */
  onChange: (next: string[]) => void;
  /** 元数据加载态 */
  loading?: boolean;
  /** 紧凑模式：去除边框与卡片样式（用于嵌入 wizard） */
  compact?: boolean;
}

const RING_ORDER: Array<{
  key: DomainMeta['ring'];
  bg: string;
  text: string;
  border: string;
}> = [
  { key: 'outcome', bg: 'bg-blue-50', text: 'text-blue-700', border: 'border-blue-200' },
  { key: 'direct', bg: 'bg-indigo-50', text: 'text-indigo-700', border: 'border-indigo-200' },
  { key: 'indirect', bg: 'bg-slate-50', text: 'text-slate-600', border: 'border-slate-200' },
  { key: 'constraint', bg: 'bg-rose-50', text: 'text-rose-700', border: 'border-rose-200' },
];

export function DomainCombPicker({ value, onChange, loading, compact }: DomainCombPickerProps) {
  const [domains, setDomains] = useState<DomainMeta[] | null>(null);
  const [rings, setRings] = useState<DomainRing[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  // v7.2 联动：实时 /domains/check-combo 预览
  const [combo, setCombo] = useState<ComboCheckResult | null>(null);
  const [comboLoading, setComboLoading] = useState(false);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // 域元数据加载
  useEffect(() => {
    let abort = false;
    (async () => {
      try {
        const r = await fetch('/api/v1/domains/domains');
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const d = await r.json();
        if (abort) return;
        setDomains(d.domains);
        setRings(d.rings);
        setTotalCount(d.total_count);
      } catch (e) {
        if (!abort) setErr(e instanceof Error ? e.message : '加载失败');
      }
    })();
    return () => {
      abort = true;
    };
  }, []);

  // v7.2 联动：value 变化 → 防抖 300ms 调 check-combo
  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    if (!value || value.length === 0) {
      setCombo(null);
      return;
    }
    setComboLoading(true);
    debounceRef.current = setTimeout(async () => {
      try {
        const r = await fetch('/api/v1/domains/domains/check-combo', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ codes: value }),
        });
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const d = await r.json();
        setCombo(d);
      } catch (e) {
        console.error('check-combo failed', e);
      } finally {
        setComboLoading(false);
      }
    }, 300);
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [value]);

  const byRing = useMemo(() => {
    if (!domains) return new Map<string, DomainMeta[]>();
    const m = new Map<string, DomainMeta[]>();
    for (const d of domains) {
      const arr = m.get(d.ring) || [];
      arr.push(d);
      m.set(d.ring, arr);
    }
    return m;
  }, [domains]);

  const selectedReady = useMemo(
    () => (domains || []).filter((d) => value.includes(d.code) && d.status === 'READY').length,
    [domains, value],
  );
  const selectedReserved = useMemo(
    () => (domains || []).filter((d) => value.includes(d.code) && d.status === 'RESERVED').length,
    [domains, value],
  );

  const toggle = (code: string) => {
    if (value.includes(code)) onChange(value.filter((c) => c !== code));
    else onChange([...value, code]);
  };

  if (loading || !domains) {
    return (
      <div className="flex items-center gap-2 text-sm text-slate-500 py-2">
        <Loader2 className="h-4 w-4 animate-spin" />
        域加载中…
      </div>
    );
  }
  if (err) {
    return (
      <div className="text-sm text-rose-600 flex items-center gap-1.5 py-2">
        <AlertTriangle className="h-4 w-4" />
        {`域加载失败：${err}`}
      </div>
    );
  }

  const wrapCls = compact ? '' : 'rounded-lg border border-slate-200 bg-white p-4';
  return (
    <div className={wrapCls}>
      {/* 标题 + 状态汇总 */}
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2 text-sm font-medium text-slate-800">
          <Grid3x3 className="h-4 w-4 text-indigo-600" />
          业务域选择
        </div>
        <div className="text-2xs text-slate-500 flex items-center gap-2">
          <span>
            {`已选 ${value.length}/${totalCount}`}
          </span>
          <span className="inline-flex items-center gap-0.5 text-emerald-700">
            <CheckCircle2 className="h-3 w-3" />
            {`可选 ${selectedReady}`}
          </span>
          {selectedReserved > 0 && (
            <span className="inline-flex items-center gap-0.5 text-amber-700">
              <AlertTriangle className="h-3 w-3" />
              {`保留 ${selectedReserved}`}
            </span>
          )}
        </div>
      </div>

      {/* 4 圈 × 12 域 */}
      <div className="space-y-3">
        {RING_ORDER.map(({ key, bg, text, border }) => {
          const items = byRing.get(key) || [];
          const ringMeta = rings.find((r) => r.key === key);
          return (
            <div key={key} className={`rounded-md border ${border} ${bg} p-2.5`}>
              <div className={`text-2xs font-medium uppercase tracking-wide mb-2 ${text}`}>
                {ringMeta?.label_zh || key} · {ringMeta?.label_en}
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2">
                {items.map((d) => {
                  const selected = value.includes(d.code);
                  const ready = d.status === 'READY';
                  return (
                    <button
                      key={d.code}
                      type="button"
                      onClick={() => toggle(d.code)}
                      className={`text-left rounded border p-2 transition relative ${
                        selected
                          ? ready
                            ? 'border-emerald-400 bg-white shadow-sm'
                            : 'border-amber-400 bg-white shadow-sm'
                          : 'border-slate-200 bg-white/60 hover:bg-white'
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span
                          className={`text-2xs font-mono px-1 rounded ${
                            ready ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-100 text-slate-500'
                          }`}
                        >
                          {d.code}
                        </span>
                        {selected ? (
                          <Check className={`h-3.5 w-3.5 ${ready ? 'text-emerald-600' : 'text-amber-600'}`} />
                        ) : (
                          <Circle className="h-3.5 w-3.5 text-slate-300" />
                        )}
                      </div>
                      <div className="text-xs font-medium text-slate-800 mt-1 truncate">
                        {d.name_zh}
                      </div>
                      <div className="text-2xs text-slate-500 truncate">
                        {d.name_en}
                        {d.subitems.length > 0 && ` · ${d.subitems.join('+')}`}
                      </div>
                      {!ready && (
                        <div className="text-2xs text-amber-600 mt-0.5">保留</div>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      {/* 底部说明 */}
      <div className="text-2xs text-slate-500 mt-2">
        提示：业务域确定后不可修改
      </div>

      {/* v7.2 联动预览：实时 /domains/check-combo */}
      {value && value.length > 0 && (
        <div className="mt-3 rounded-md border border-indigo-200 bg-indigo-50/40 p-3 space-y-2">
          <div className="flex items-center gap-1.5 text-xs font-medium text-indigo-800">
            <Link2 className="h-3.5 w-3.5" />
            关联规则
            {comboLoading && <Loader2 className="h-3 w-3 animate-spin text-slate-400" />}
          </div>
          {combo && (
            <>
              {/* 已落地 → 自动绑定 L2 规则集 */}
              {combo.ready.length > 0 && (
                <div className="space-y-1">
                  <div className="text-2xs text-emerald-700 font-medium">
                    {`已关联规则 ${combo.ready.length}`}
                  </div>
                  <ul className="space-y-0.5">
                    {combo.ready.map((r) => (
                      <li
                        key={r.code}
                        className="text-2xs text-slate-700 flex items-center gap-1.5"
                      >
                        <CheckCircle2 className="h-3 w-3 text-emerald-500 shrink-0" />
                        <span className="font-mono text-slate-500">{r.code}</span>
                        <span>→</span>
                        <span className="font-mono text-emerald-700">{r.rule_code}</span>
                        <span className="text-slate-500">· {r.rule_name_zh}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {/* 预留域 → 治理审批 */}
              {combo.reserved.length > 0 && (
                <div className="space-y-1">
                  <div className="text-2xs text-amber-700 font-medium flex items-center gap-1">
                    <ShieldCheck className="h-3 w-3" />
                    {`需治理审批 ${combo.reserved.length}`}
                  </div>
                  <ul className="space-y-0.5">
                    {combo.reserved.map((r) => (
                      <li
                        key={r.code}
                        className="text-2xs text-slate-700 flex items-center gap-1.5"
                      >
                        <AlertTriangle className="h-3 w-3 text-amber-500 shrink-0" />
                        <span className="font-mono text-slate-500">{r.code}</span>
                        <span>→</span>
                        <span className="text-amber-700">{r.fallback}</span>
                        <span className="text-slate-500">·</span>
                        <span className="text-slate-500">
                          {`治理角色：${r.governance_role}`}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {/* 数据缺失（未知域） */}
              {combo.missing_data.length > 0 && (
                <div className="text-2xs text-rose-600">
                  {`数据缺失：${combo.missing_data.join(', ')}`}
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
