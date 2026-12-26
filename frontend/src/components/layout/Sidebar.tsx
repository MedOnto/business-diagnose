// 集团业务诊断平台 - 侧栏组件（4大模块：诊断中心/项目管理/数据与规则/系统）
import { memo, useState } from 'react';
import { NavLink } from 'react-router-dom';
import * as Dialog from '@radix-ui/react-dialog';
import { ChevronDown, ChevronRight, X } from 'lucide-react';
import { useAppStore } from '@/store/appStore';
import { useAuthStore } from '@/store/authStore';
import ProjectSelector from '@/components/ProjectSelector';
import { MENU_SECTIONS, type MenuItem, type MenuSection } from './navigation';

// 单个 section（可折叠）
function Section({
  section,
  collapsed,
  onNavigate,
}: {
  onNavigate?: () => void;
  section: MenuSection;
  collapsed: boolean;
}) {
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const [open, setOpen] = useState(true);

  // section 整体权限过滤
  if (section.perm && !hasPermission(section.perm)) return null;

  const SectionIcon = section.icon;

  // 折叠态只显示图标
  if (collapsed) {
    return (
      <div className="space-y-1">
        {section.items.map((item) => (
          <SidebarItem key={item.path} item={item} collapsed={true} onNavigate={onNavigate} />
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-1">
      {/* section 标题（点击折叠）— 一级菜单：分类标签样式 */}
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="group w-full flex items-center justify-between px-3 pt-3 pb-1.5 text-xs font-medium text-slate-500 hover:text-slate-800 rounded-md"
      >
        <div className="flex items-center gap-1.5">
          <SectionIcon className="h-3.5 w-3.5" />
          <span>{section.label}</span>
        </div>
        {open ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
      </button>
      {/* section 子菜单 */}
      {open && (
        <div className="space-y-0.5">
          {section.items.map((item) => (
            <SidebarItem key={item.path} item={item} collapsed={false} onNavigate={onNavigate} />
          ))}
        </div>
      )}
    </div>
  );
}

// 单个菜单项
function SidebarItem({
  item,
  collapsed,
  onNavigate,
}: {
  onNavigate?: () => void;
  item: MenuItem;
  collapsed: boolean;
}) {
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const Icon = item.icon;

  // 单项权限过滤
  if (item.perm && !hasPermission(item.perm)) return null;

  const label = item.label;

  return (
    <NavLink
      to={item.path}
      onClick={onNavigate}
      title={collapsed ? label : undefined}
      className={({ isActive }) =>
        `group relative flex items-center gap-2.5 px-2.5 py-1.5 ml-1 rounded-md text-sm transition-colors ${
          isActive
            ? 'bg-slate-200/65 text-slate-950 font-semibold'
            : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
        } ${collapsed ? 'justify-center ml-0' : ''}`
      }
    >
      <Icon className="h-4 w-4 shrink-0" />
      {!collapsed && <span className="truncate">{label}</span>}
      {collapsed && (
        <span className="pointer-events-none absolute left-full ml-2 px-2 py-1 text-xs bg-slate-800 text-white rounded opacity-0 group-hover:opacity-100 whitespace-nowrap z-50 shadow-lg">
          {label}
        </span>
      )}
    </NavLink>
  );
}

function SidebarMenu({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  const hasPermission = useAuthStore((state) => state.hasPermission);
  const sections = MENU_SECTIONS.filter((section) => !section.perm || hasPermission(section.perm));
  return (
    <>
      {!collapsed && <ProjectSelector />}
      <nav aria-label="主导航" className="flex-1 overflow-y-auto px-2 py-2">
        {sections.map((section) => <Section key={section.id} section={section} collapsed={collapsed} onNavigate={onNavigate} />)}
        {sections.length === 0 && <p className="px-3 py-2 text-xs text-slate-500">无可见菜单</p>}
      </nav>
    </>
  );
}

export const Sidebar = memo(function Sidebar({ mobileOpen, setMobileOpen }: {
  mobileOpen: boolean;
  setMobileOpen: (open: boolean) => void;
}) {
  const collapsed = useAppStore((state) => state.sidebarCollapsed);
  return (
    <>
      <aside className={`hidden shrink-0 flex-col border-r border-subtle bg-panel md:flex ${collapsed ? 'w-14' : 'w-56'}`}>
        <SidebarMenu collapsed={collapsed} />
      </aside>
      <Dialog.Root open={mobileOpen} onOpenChange={setMobileOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="dialog-overlay fixed inset-0 z-[68] bg-slate-950/35 md:hidden" />
          <Dialog.Content
            className="dialog-surface fixed inset-y-0 left-0 z-[69] flex w-64 max-w-[85vw] flex-col border-r border-subtle bg-panel shadow-xl outline-none md:hidden"
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              document.querySelector<HTMLElement>('button[aria-label="打开导航"]')?.focus();
            }}
          >
            <div className="flex items-center justify-between border-b border-subtle px-4 py-3">
              <Dialog.Title className="text-sm font-semibold text-slate-950">导航</Dialog.Title>
              <Dialog.Description className="sr-only">选择要打开的页面</Dialog.Description>
              <Dialog.Close aria-label="关闭导航" className="rounded p-1 text-slate-600 hover:bg-slate-100"><X size={18} /></Dialog.Close>
            </div>
            <SidebarMenu collapsed={false} onNavigate={() => setMobileOpen(false)} />
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
});

export default Sidebar;
