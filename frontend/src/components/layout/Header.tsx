// 集团业务诊断 - 顶栏组件
// 高度 64px：折叠按钮 + Logo + 通知 / 用户菜单
import { memo } from 'react';
import { useNavigate } from 'react-router-dom';
import * as MenuPrimitive from '@radix-ui/react-dropdown-menu';
import * as Popover from '@radix-ui/react-popover';
import {
  Bell,
  ChevronDown,
  LogOut,
  Menu,
  PanelLeftClose,
  Search,
  Activity,
} from 'lucide-react';
import { useAppStore, type Notification } from '@/store/appStore';
import { useAuthStore } from '@/store/authStore';

// 角色中文映射
const ROLE_LABELS: Record<string, string> = {
  admin: '管理员',
  management: '管理层',
  region_manager: '大区经理',
  district_manager: '地区经理',
  representative: '代表',
  analyst: '分析师',
  compliance: '合规',
  auditor: '审计员',
  data_owner: '数据所有者',
};

// 通知类型样式
const NOTIFICATION_STYLES: Record<Notification['type'], string> = {
  info: 'bg-blue-50 text-blue-700 border-blue-200',
  success: 'bg-green-50 text-green-700 border-green-200',
  warning: 'bg-yellow-50 text-yellow-700 border-yellow-200',
  error: 'bg-red-50 text-red-700 border-red-200',
};

// 通知项
function NotificationItem({ n, onRead }: { n: Notification; onRead: (id: string) => void }) {
  return (
    <button
      type="button"
      onClick={() => onRead(n.id)}
      className={`w-full text-left px-3 py-2 border-b border-slate-100 last:border-b-0 hover:bg-slate-50 transition ${
        n.read ? 'opacity-60' : ''
      }`}
    >
      <div className="flex items-start gap-2">
        {!n.read && <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-red-500 shrink-0" />}
        <div className="flex-1 min-w-0">
          <div className="text-sm font-medium text-slate-700 truncate">{n.title}</div>
          {n.message && (
            <div className="text-xs text-slate-500 mt-0.5 line-clamp-2">{n.message}</div>
          )}
          <div className="text-2xs text-slate-400 mt-1">
            {new Date(n.createdAt).toLocaleString()}
          </div>
        </div>
      </div>
    </button>
  );
}

// 顶栏
export const Header = memo(function Header({ onSearch, onMobileNav }: { onSearch: () => void; onMobileNav: () => void }) {
  const navigate = useNavigate();

  const toggleSidebar = useAppStore((s) => s.toggleSidebar);
  const sidebarCollapsed = useAppStore((s) => s.sidebarCollapsed);
  const notifications = useAppStore((s) => s.notifications);
  const markNotificationRead = useAppStore((s) => s.markNotificationRead);
  const clearNotifications = useAppStore((s) => s.clearNotifications);

  const user = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);

  const unreadCount = notifications.filter((n) => !n.read).length;

  // 退出登录
  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  // 用户首字母作为头像占位
  const avatarChar = user?.name?.charAt(0)?.toUpperCase() ?? '?';

  return (
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center justify-between border-b border-subtle bg-white/80 px-4 backdrop-blur-md">
      {/* 左侧：折叠按钮 + Logo */}
      <div className="flex items-center gap-3">
        <button type="button" onClick={onMobileNav} aria-label="打开导航" className="rounded-md p-2 text-slate-600 hover:bg-slate-100 md:hidden">
          <Menu size={20} aria-hidden />
        </button>
        <button
          type="button"
          onClick={toggleSidebar}
          className="hidden rounded-md p-2 text-slate-600 transition hover:bg-slate-100 md:inline-flex"
          aria-label={sidebarCollapsed ? '展开侧栏' : '折叠侧栏'}
          aria-expanded={!sidebarCollapsed}
        >
          {sidebarCollapsed ? <Menu className="h-5 w-5" /> : <PanelLeftClose className="h-5 w-5" />}
        </button>
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-md bg-slate-900 text-white">
            <Activity size={16} aria-hidden />
          </div>
          <span className="hidden font-medium text-slate-800 sm:inline">集团业务诊断</span>
        </div>
      </div>

      {/* 右侧：通知 / 用户 */}
      <div className="flex items-center gap-1">
        <button type="button" onClick={onSearch} aria-label="搜索与跳转" className="mr-2 flex items-center gap-2 rounded-lg border border-subtle bg-panel px-2.5 py-1.5 text-xs text-slate-600 hover:bg-slate-100">
          <Search size={15} aria-hidden />
          <span className="hidden sm:inline">搜索与跳转</span>
          <kbd className="hidden rounded border border-subtle bg-card px-1 font-mono sm:inline">{/Mac|iPhone|iPad/.test(navigator.userAgent) ? '⌘K' : 'Ctrl K'}</kbd>
        </button>
        <Popover.Root>
          <Popover.Trigger asChild>
          <button
            type="button"
            className="relative p-2 rounded-md text-slate-600 hover:bg-slate-100 transition"
            aria-label={unreadCount ? `通知，${unreadCount} 条未读` : "通知"}
          >
            <Bell className="h-5 w-5" />
            {unreadCount > 0 && (
              <span className="absolute top-1 right-1 inline-flex items-center justify-center min-w-[16px] h-4 px-1 text-2xs font-medium text-white bg-red-500 rounded-full">
                {unreadCount > 9 ? '9+' : unreadCount}
              </span>
            )}
          </button>
          </Popover.Trigger>
          <Popover.Portal>
            <Popover.Content align="end" sideOffset={8} aria-label="通知" className="surface-card z-[65] w-80 max-w-[calc(100vw-1.5rem)] overflow-hidden">
            <div className="flex items-center justify-between px-3 py-2 border-b border-slate-100">
              <span className="text-sm font-medium text-slate-700">通知</span>
              {notifications.length > 0 && (
                <button
                  type="button"
                  onClick={() => clearNotifications()}
                  className="text-xs text-slate-500 hover:text-slate-700"
                >
                  清空
                </button>
              )}
            </div>
            <div className="max-h-80 overflow-y-auto">
              {notifications.length === 0 ? (
                <div className="px-3 py-8 text-center text-sm text-slate-400">暂无通知</div>
              ) : (
                notifications.map((n) => (
                  <div
                    key={n.id}
                    className={`border-l-2 mx-1 my-1 rounded ${
                      NOTIFICATION_STYLES[n.type]
                    }`}
                  >
                    <NotificationItem n={n} onRead={markNotificationRead} />
                  </div>
                ))
              )}
            </div>
            </Popover.Content>
          </Popover.Portal>
        </Popover.Root>

        {user && (
          <MenuPrimitive.Root>
            <MenuPrimitive.Trigger asChild>
              <button type="button" aria-label={`账号菜单，${user.name}`} className="ml-2 flex items-center gap-2 rounded-md px-1.5 py-1 hover:bg-slate-100">
                <span className="flex size-7 items-center justify-center rounded-full bg-slate-800 text-xs font-medium text-white">{avatarChar}</span>
                <span className="hidden max-w-28 truncate text-sm text-slate-700 sm:inline">{user.name}</span>
                <ChevronDown size={12} aria-hidden />
              </button>
            </MenuPrimitive.Trigger>
            <MenuPrimitive.Portal>
              <MenuPrimitive.Content align="end" sideOffset={8} className="surface-card z-[65] w-52 p-1">
                <MenuPrimitive.Label className="px-3 py-2">
                  <div className="truncate text-sm font-medium text-slate-900">{user.name}</div>
                  <div className="text-xs text-slate-500">{user.roles?.[0] ? (ROLE_LABELS[user.roles[0]] || user.roles[0]) : ''}</div>
                </MenuPrimitive.Label>
                <MenuPrimitive.Separator className="my-1 border-t border-subtle" />
                <MenuPrimitive.Item onSelect={handleLogout} className="flex cursor-pointer items-center gap-2 rounded-md px-3 py-2 text-sm text-rose-700 outline-none data-highlighted:bg-rose-50">
                  <LogOut size={15} aria-hidden />退出登录
                </MenuPrimitive.Item>
              </MenuPrimitive.Content>
            </MenuPrimitive.Portal>
          </MenuPrimitive.Root>
        )}
      </div>
    </header>
  );
});

export default Header;
