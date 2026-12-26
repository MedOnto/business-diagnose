// 集团业务诊断系统 - 应用 Store
// 主题 / 侧边栏 / 通知 / Dashboard 角色视图（仅持久化 sidebarCollapsed/theme/roleCockpitView）
import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';

const APP_STORAGE_KEY = 'app_storage';

// 通知
export interface Notification {
  id: string;
  type: 'info' | 'success' | 'warning' | 'error';
  title: string;
  message?: string;
  read: boolean;
  createdAt: string;
}

export type Theme = 'light' | 'dark';

// P2 §4.5 角色驾驶舱视图（P0 实现：前端 state，无后端耦合）
export type RoleCockpitView = 'rep' | 'district_manager' | 'region_manager' | 'executive' | 'compliance' | 'auditor';

export interface AppState {
  sidebarCollapsed: boolean;
  theme: Theme;
  notifications: Notification[];
  roleCockpitView: RoleCockpitView;
  selectedProjectId: string | null; // 当前选中的诊断项目ID（多项目支持）

  // actions
  toggleSidebar: () => void;
  setTheme: (theme: Theme) => void;
  pushNotification: (n: Notification) => void;
  markNotificationRead: (id: string) => void;
  clearNotifications: () => void;
  setRoleCockpitView: (v: RoleCockpitView) => void;
  setSelectedProjectId: (id: string | null) => void;
}

// 持久化的字段（notifications / roleCockpitView 都保留以便多端一致）
interface PersistedApp {
  sidebarCollapsed: boolean;
  theme: Theme;
  roleCockpitView: RoleCockpitView;
  selectedProjectId: string | null;
}

export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
      sidebarCollapsed: false,
      theme: 'light',
      notifications: [],
      roleCockpitView: 'rep', // 默认代表视图
      selectedProjectId: null, // 默认不选项目（显示全部）

      toggleSidebar: () =>
        set((state) => ({ sidebarCollapsed: !state.sidebarCollapsed })),

      setTheme: (theme: Theme) => set({ theme }),

      pushNotification: (n: Notification) =>
        set((state) => ({ notifications: [n, ...state.notifications] })),

      markNotificationRead: (id: string) =>
        set((state) => ({
          notifications: state.notifications.map((n) =>
            n.id === id ? { ...n, read: true } : n
          ),
        })),

      clearNotifications: () => set({ notifications: [] }),

      setRoleCockpitView: (v: RoleCockpitView) => set({ roleCockpitView: v }),

      setSelectedProjectId: (id: string | null) => set({ selectedProjectId: id }),
    }),
    {
      name: APP_STORAGE_KEY,
      storage: createJSONStorage(() => localStorage),
      partialize: (state): PersistedApp => ({
        sidebarCollapsed: state.sidebarCollapsed,
        theme: state.theme,
        roleCockpitView: state.roleCockpitView,
        selectedProjectId: state.selectedProjectId,
      }),
    }
  )
);

export default useAppStore;
