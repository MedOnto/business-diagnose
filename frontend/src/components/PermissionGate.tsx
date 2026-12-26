// 集团业务诊断 - 权限门控组件
// 根据 perm/role 控制子节点是否渲染
import { memo, type ReactNode } from 'react';
import { useAuthStore } from '@/store/authStore';

export interface PermissionGateProps {
  perm?: string | string[]; // 任一权限即可
  role?: string | string[]; // 任一角色即可
  fallback?: ReactNode; // 无权限时显示（默认 null）
  children: ReactNode;
}

// 判断是否满足权限数组中任一权限
function matchAnyPerm(
  has: (perm: string) => boolean,
  perm: string | string[] | undefined
): boolean {
  if (perm === undefined) return false;
  if (Array.isArray(perm)) return perm.length === 0 || perm.some((p) => has(p));
  return has(perm);
}

// 判断是否满足角色数组中任一角色
function matchAnyRole(
  has: (role: string) => boolean,
  role: string | string[] | undefined
): boolean {
  if (role === undefined) return false;
  if (Array.isArray(role)) return role.length === 0 || role.some((r) => has(r));
  return has(role);
}

// 权限门控组件
// 规则：
// - 不传 perm 和 role 时，直接显示 children
// - 传 perm 或 role 时，任一满足即显示（OR 逻辑）
// - 都不满足时显示 fallback（默认 null）
export const PermissionGate = memo(function PermissionGate({
  perm,
  role,
  fallback = null,
  children,
}: PermissionGateProps) {
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const hasRole = useAuthStore((s) => s.hasRole);

  // 都未传：直接放行
  if (perm === undefined && role === undefined) {
    return <>{children}</>;
  }

  const permOk = perm !== undefined ? matchAnyPerm(hasPermission, perm) : false;
  const roleOk = role !== undefined ? matchAnyRole(hasRole, role) : false;

  if (permOk || roleOk) {
    return <>{children}</>;
  }
  return <>{fallback}</>;
});
