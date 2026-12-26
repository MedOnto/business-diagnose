// 集团业务诊断系统 - 认证 Store
// Zustand 5 + persist 中间件
import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import type { User } from '@/types';

// localStorage key
const AUTH_STORAGE_KEY = 'auth_storage';

export interface AuthState {
  user: User | null;
  token: string | null;
  permissions: string[];
  isAuthenticated: boolean;

  // actions
  login: (token: string, user: User) => void;
  logout: () => void;
  hasPermission: (perm: string) => boolean;
  hasRole: (role: string) => boolean;
  loadFromStorage: () => void;
}

// 内部状态（未持久化的运行时副本）
interface AuthRuntime {
  user: User | null;
  token: string | null;
  permissions: string[];
  isAuthenticated: boolean;
}

// 持久化的数据结构（仅 token + user + permissions）
interface PersistedAuth {
  token: string | null;
  user: User | null;
  permissions: string[];
}

// 从 localStorage 读取持久化数据
function readPersistedAuth(): PersistedAuth {
  if (typeof window === 'undefined') {
    return { token: null, user: null, permissions: [] };
  }
  try {
    const raw = localStorage.getItem(AUTH_STORAGE_KEY);
    if (!raw) return { token: null, user: null, permissions: [] };
    const parsed = JSON.parse(raw) as { state?: PersistedAuth };
    return {
      token: parsed.state?.token ?? null,
      user: parsed.state?.user ?? null,
      permissions: parsed.state?.permissions ?? [],
    };
  } catch {
    return { token: null, user: null, permissions: [] };
  }
}

// 初始运行时状态：自动从 localStorage 恢复
const initialPersisted = readPersistedAuth();

const initialRuntime: AuthRuntime = {
  user: initialPersisted.user,
  token: initialPersisted.token,
  permissions: initialPersisted.permissions,
  isAuthenticated: Boolean(initialPersisted.token && initialPersisted.user),
};

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      user: initialRuntime.user,
      token: initialRuntime.token,
      permissions: initialRuntime.permissions,
      isAuthenticated: initialRuntime.isAuthenticated,

      login: (token: string, user: User) => {
        const permissions = user.permissions ?? [];
        set({
          token,
          user,
          permissions,
          isAuthenticated: true,
        });
      },

      logout: () => {
        set({
          token: null,
          user: null,
          permissions: [],
          isAuthenticated: false,
        });
      },

      hasPermission: (perm: string) => {
        const state = get();
        // admin 角色直接放行
        if (state.user?.roles?.includes('admin')) return true;
        // 通配权限
        if (state.permissions.includes('*')) return true;
        return state.permissions.includes(perm);
      },

      hasRole: (role: string) => {
        const state = get();
        return state.user?.roles?.includes(role) ?? false;
      },

      loadFromStorage: () => {
        const persisted = readPersistedAuth();
        set({
          token: persisted.token,
          user: persisted.user,
          permissions: persisted.permissions,
          isAuthenticated: Boolean(persisted.token && persisted.user),
        });
      },
    }),
    {
      name: AUTH_STORAGE_KEY,
      storage: createJSONStorage(() => localStorage),
      // 仅持久化 token + user + permissions
      partialize: (state): PersistedAuth => ({
        token: state.token,
        user: state.user,
        permissions: state.permissions,
      }),
    }
  )
);

export default useAuthStore;
