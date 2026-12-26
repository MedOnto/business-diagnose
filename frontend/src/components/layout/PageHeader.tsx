import type { ReactNode } from 'react';
import { ChevronRight } from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';
import { MENU_SECTIONS } from './navigation';

export function Breadcrumbs() {
  const { pathname } = useLocation();
  if (pathname === '/' || pathname === '/workspace') return null;
  const entry = MENU_SECTIONS.flatMap((group) => group.items)
    .find((item) => pathname === item.path || pathname.startsWith(item.path + '/'));
  if (!entry) return null;
  const detail = pathname !== entry.path;
  return (
    <nav aria-label="面包屑" className="mb-4 flex items-center gap-2 text-xs text-slate-500">
      <Link to="/workspace" className="hover:text-slate-900">工作台</Link>
      <ChevronRight size={12} aria-hidden />
      {detail ? (
        <>
          <Link to={entry.path} className="hover:text-slate-900">{entry.label}</Link>
          <ChevronRight size={12} aria-hidden />
          <span aria-current="page">详情</span>
        </>
      ) : <span aria-current="page" className="text-slate-700">{entry.label}</span>}
    </nav>
  );
}

export function PageHeader({ title, description, actions }: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-950">{title}</h1>
        {description && <div className="mt-1 text-sm text-slate-500">{description}</div>}
      </div>
      {actions}
    </div>
  );
}
