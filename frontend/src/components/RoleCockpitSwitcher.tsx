// 集团业务诊断 - 角色驾驶舱切换器（提案 P2 §4.5）
// 用途：Dashboard 顶部切换 6 个角色视图（rep / district_manager / region_manager / executive / compliance / auditor）
// 关键：
//   1) 复用 DashboardPage，不新建 Page
//   2) 切换无刷新（前端 state 持久化到 appStore）
//   3) ABAC 权限过滤：仅显示当前用户可访问的角色
//   4) 角色 = 1 个（默认），多角色 = 顶部选择器切换
import { memo } from 'react';
import { useAppStore, type RoleCockpitView } from '@/store/appStore';
import { useAuthStore } from '@/store/authStore';
import { Briefcase, Eye, Landmark, ShieldCheck, Stethoscope, User } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';

interface RoleOption {
  key: RoleCockpitView;
  label: string;
  icon: LucideIcon;
  /** 可访问该视图的权限（任一满足即可） */
  perms: string[];
  description: string;
}

const ROLE_OPTIONS: RoleOption[] = [
  {
    key: 'rep',
    label: '代表',
    icon: User,
    perms: ['case:read_own'],
    description: '我的诊断卡 / 我的计划 / 我的待办',
  },
  {
    key: 'district_manager',
    label: '地区经理',
    icon: Briefcase,
    perms: ['case:read', 'plan:approve'],
    description: '所辖代表的诊断 + 计划审批',
  },
  {
    key: 'region_manager',
    label: '大区经理',
    icon: Landmark,
    perms: ['case:read_all', 'plan:approve'],
    description: '多地区穿透 + 跨域关联',
  },
  {
    key: 'executive',
    label: '高管',
    icon: Stethoscope,
    perms: ['case:read_all', 'report:read'],
    description: '全局 4 圈 + 风险传导链 + 趋势',
  },
  {
    key: 'compliance',
    label: '合规',
    icon: ShieldCheck,
    perms: ['governance:read'],
    description: '黑灯聚焦 + 治理状态条',
  },
  {
    key: 'auditor',
    label: '审计',
    icon: Eye,
    perms: ['audit:read'],
    description: '审计 KPI + 治理中心',
  },
];

export const RoleCockpitSwitcher = memo(function RoleCockpitSwitcher() {
  const view = useAppStore((s) => s.roleCockpitView);
  const setView = useAppStore((s) => s.setRoleCockpitView);
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const isAdmin = useAuthStore((s) => s.user?.roles?.includes('admin'));

  // 过滤当前用户可访问的角色
  const visibleOptions = ROLE_OPTIONS.filter(
    (o) => isAdmin || o.perms.some((p) => hasPermission(p))
  );

  // 全部不可见时 fallback（防御性）
  if (visibleOptions.length === 0) {
    return null;
  }

  // 若当前 view 已不可见，回退到第一个
  if (!visibleOptions.some((o) => o.key === view)) {
    setView(visibleOptions[0].key);
  }

  return (
    <div className="inline-flex items-center gap-0.5 rounded-md border border-slate-200 bg-slate-50 p-0.5">
      {visibleOptions.map((o) => {
        const Icon = o.icon;
        const active = view === o.key;
        return (
          <button
            key={o.key}
            type="button"
            onClick={() => setView(o.key)}
            title={o.description}
            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs font-medium transition ${
              active
                ? 'bg-white text-blue-700 shadow-sm border border-slate-200'
                : 'text-slate-600 hover:text-slate-800 hover:bg-white/60 border border-transparent'
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            <span>{o.label}</span>
          </button>
        );
      })}
    </div>
  );
});

export default RoleCockpitSwitcher;
