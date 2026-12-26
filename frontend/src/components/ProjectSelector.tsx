import * as Dropdown from '@radix-ui/react-dropdown-menu';
import { useQuery } from '@tanstack/react-query';
import { Check, ChevronDown, FolderKanban } from 'lucide-react';
import { api } from '@/services/api';
import { useAppStore } from '@/store/appStore';
import { useAuthStore } from '@/store/authStore';

export default function ProjectSelector() {
  const selected = useAppStore((s) => s.selectedProjectId);
  const select = useAppStore((s) => s.setSelectedProjectId);
  const canRead = useAuthStore((s) => s.hasPermission('project:read'));
  const query = useQuery({ queryKey: ['projects'], queryFn: () => api.projects.list(), enabled: canRead });
  if (!canRead) return null;
  const projects = query.data ?? [];

  return (
    <Dropdown.Root>
      <Dropdown.Trigger className="mx-3 my-3 flex min-w-0 items-center gap-2 rounded-lg border border-subtle bg-card px-2.5 py-2 text-sm text-slate-700 hover:bg-slate-50">
        <FolderKanban size={15} aria-hidden />
        <span className="flex-1 truncate text-left">{projects.find((project) => project.id === selected)?.name ?? '全部项目'}</span>
        <ChevronDown size={13} aria-hidden />
      </Dropdown.Trigger>
      <Dropdown.Portal>
        <Dropdown.Content sideOffset={4} align="start" className="surface-card z-[65] max-h-[min(18rem,var(--radix-dropdown-menu-content-available-height))] w-[var(--radix-dropdown-menu-trigger-width)] overflow-auto p-1">
          <Dropdown.RadioGroup value={selected ?? ''} onValueChange={(id) => select(id || null)}>
            {[{ id: '', name: '全部项目' }, ...projects].map(({ id, name }) => (
              <Dropdown.RadioItem value={id} key={id} className="flex cursor-pointer items-center justify-between gap-2 rounded-md px-2 py-1.5 text-sm outline-none data-highlighted:bg-slate-100">
                <span className="truncate">{name}</span>
                <Dropdown.ItemIndicator><Check size={15} /></Dropdown.ItemIndicator>
              </Dropdown.RadioItem>
            ))}
          </Dropdown.RadioGroup>
          {query.isPending && <p className="p-2 text-xs text-slate-500">正在加载项目</p>}
          {query.isError && <p className="p-2 text-xs text-rose-700">无法加载项目</p>}
        </Dropdown.Content>
      </Dropdown.Portal>
    </Dropdown.Root>
  );
}
