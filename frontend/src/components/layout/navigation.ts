import {
  Activity,
  AlertTriangle,
  BarChart3,
  Database,
  FileText,
  FolderKanban,
  GitBranch,
  Heart,
  Home,
  Layers,
  ListTodo,
  Scale,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  TrendingUp,
  Workflow,
  type LucideIcon,
} from 'lucide-react';

export interface MenuItem {
  path: string;
  label: string;        // 直接中文标签
  icon: LucideIcon;
  perm: string | null;
}

// 菜单分组（4大模块）
export interface MenuSection {
  id: string;
  label: string;
  icon: LucideIcon;
  perm?: string | null;
  items: MenuItem[];
}

export const MENU_SECTIONS: MenuSection[] = [
  // ① 诊断中心（业务用户主入口）
  {
    id: 'diagnose',
    label: '诊断中心',
    icon: Stethoscope,
    items: [
      { path: '/workspace', label: '工作台', icon: Home, perm: null },
      { path: '/my-cards', label: '我的诊断卡', icon: FileText, perm: 'case:read_own' },
      { path: '/my-todos', label: '我的待办', icon: ListTodo, perm: null },
      { path: '/appeals', label: '申诉管理', icon: Heart, perm: 'case:appeal' },
      { path: '/plans', label: '改进计划', icon: TrendingUp, perm: 'plan:create' },
      { path: '/escalations', label: '升级跟踪', icon: AlertTriangle, perm: 'workflow:escalate' },
    ],
  },
  // ② 项目管理
  {
    id: 'projects',
    label: '项目管理',
    icon: FolderKanban,
    items: [
      { path: '/projects', label: '项目列表', icon: FolderKanban, perm: 'project:read' },
      { path: '/project-templates', label: '项目模板', icon: Layers, perm: 'project:read' },
      { path: '/runs', label: '诊断运行', icon: Activity, perm: 'run:read' },
    ],
  },
  // ③ 数据与规则
  {
    id: 'data-rules',
    label: '数据与规则',
    icon: Database,
    items: [
      { path: '/ingestion', label: '数据采集', icon: Database, perm: 'data:read' },
      { path: '/metrics', label: '指标管理', icon: BarChart3, perm: null },
      { path: '/rules', label: '规则策略', icon: Scale, perm: 'rule:create' },
      { path: '/diagnostic-templates', label: '诊断卡模板', icon: FileText, perm: null },
    ],
  },
  // ④ 治理中心（多项目支撑 2026-07-25）
  {
    id: 'governance',
    label: '治理中心',
    icon: ShieldCheck,
    perm: 'governance:read',
    items: [
      { path: '/pilot-readiness', label: '治理状态', icon: ShieldCheck, perm: 'governance:read' },
      { path: '/strategies', label: '策略治理', icon: Sparkles, perm: 'strategy:read' },
      { path: '/workflow-templates', label: '审批流模板', icon: Workflow, perm: 'workflow:escalate' },
    ],
  },
  // ⑤ 系统
  {
    id: 'system',
    label: '系统',
    icon: ShieldCheck,
    items: [
      { path: '/cases', label: '全部案例', icon: FileText, perm: 'case:read_all' },
      { path: '/workflows', label: '工作流', icon: GitBranch, perm: null },
      { path: '/audit', label: '审计日志', icon: ShieldCheck, perm: null },
    ],
  },
];

