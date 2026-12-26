// 治理中心状态条（K-6 治理角色统一入口）
// Dashboard 顶部集成 · 仅 governance:read 权限可见
// 6 子页 KPI 聚合：试点就绪 / 三层覆盖 / PDCA 闭环 / 知识沉淀 / 全面应用 / 跨业务中心复用
import { useEffect, useState } from 'react';
import { Loader2, ShieldCheck } from 'lucide-react';
import { api } from '@/services/api';
import type { GovernanceStatusBarReport, GovernanceStatusItem } from '@/types';

const STATUS_CLS: Record<GovernanceStatusItem['status'], string> = {
  PASS: 'border-emerald-200 bg-emerald-50 text-emerald-700',
  WARN: 'border-amber-200 bg-amber-50 text-amber-700',
  FAIL: 'border-rose-200 bg-rose-50 text-rose-700',
  PENDING: 'border-slate-200 bg-slate-50 text-slate-600',
};

const STATUS_LABEL: Record<GovernanceStatusItem['status'], string> = {
  PASS: '就绪',
  WARN: '关注',
  FAIL: '异常',
  PENDING: '未开始',
};

export function GovernanceStatusBar() {
  const [data, setData] = useState<GovernanceStatusBarReport | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await api.governance.statusBar();
        if (!cancelled) setData(res);
      } catch {
        // 静默：业务用户不报错
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  if (loading) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-4 flex items-center gap-2 text-sm text-slate-500">
        <Loader2 className="h-4 w-4 animate-spin" />
        治理中心状态加载中...
      </div>
    );
  }

  if (!data) return <p role="alert" className="text-sm text-slate-600">治理状态暂不可用。</p>;

  return (
    <div className="rounded-lg border border-indigo-200 bg-gradient-to-r from-indigo-50/60 to-white p-4 shadow-sm">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-indigo-600" />
          <h2 className="text-sm font-medium text-slate-800">治理中心 · 全局状态</h2>
          <span className="text-2xs text-slate-500">
            周期 {data.period}
          </span>
        </div>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
        {data.items.map((item) => (
          <div
            key={item.key}
            className={`rounded-md border p-2.5 ${STATUS_CLS[item.status]}`}
          >
            <div className="text-2xs font-medium opacity-80">{item.label}</div>
            <div className="text-base font-semibold mt-0.5">{item.metric}</div>
            <div className="text-2xs mt-0.5 opacity-70">
              {STATUS_LABEL[item.status]}
              {item.rate > 0 && ` · ${(item.rate * 100).toFixed(0)}%`}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export default GovernanceStatusBar;
