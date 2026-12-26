import { useEffect, useState } from 'react';
import { Command } from 'cmdk';
import { useQuery } from '@tanstack/react-query';
import { ArrowUpRight, FileText, FolderKanban, Search } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Modal } from '@/components/Modal';
import { MENU_SECTIONS } from '@/components/layout/navigation';
import { useDebounce } from '@/hooks/useDebounce';
import { api } from '@/services/api';
import { useAppStore } from '@/store/appStore';
import { useAuthStore } from '@/store/authStore';

export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (next: boolean) => void }) {
  useEffect(() => {
    function handleKey(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k' && !event.isComposing) {
        event.preventDefault();
        if (!event.repeat) onOpenChange(!open);
      }
    }
    document.addEventListener('keydown', handleKey);
    return () => document.removeEventListener('keydown', handleKey);
  }, [open, onOpenChange]);

  return (
    <Modal open={open} title="搜索与跳转" description="查找页面、项目或诊断卡编号" onClose={() => onOpenChange(false)}>
      <CommandResults open={open} close={() => onOpenChange(false)} />
    </Modal>
  );
}

function CommandResults({ open, close }: { open: boolean; close: () => void }) {
  const [input, setInput] = useState('');
  useEffect(() => {
    if (open) setInput('');
  }, [open]);
  const keyword = input.trim();
  const q = useDebounce(keyword, 250);
  const key = keyword.toLowerCase();
  const navigate = useNavigate();
  const has = useAuthStore((s) => s.hasPermission);
  const selected = useAppStore((s) => s.selectedProjectId);
  const selectProject = useAppStore((s) => s.setSelectedProjectId);
  const canReadProjects = has('project:read');
  const allCases = has('case:read_all');
  const canReadCases = allCases || has('case:read_own');
  const projects = useQuery({ queryKey: ['projects'], queryFn: () => api.projects.list(), enabled: canReadProjects });
  const results = useQuery({
    queryKey: ['command-cases', allCases, selected, q],
    queryFn: () => {
      const params = { q, size: 8, project_id: selected ?? undefined };
      return allCases ? api.cases.list(params) : api.cases.myCards(params);
    },
    enabled: canReadCases && q.length >= 2,
  });
  const sections = MENU_SECTIONS.filter((group) => !group.perm || has(group.perm));
  const pages = sections.flatMap((group) => group.items
    .filter((item) => (!item.perm || has(item.perm)) && `${group.label} ${item.label} ${item.path}`.toLowerCase().includes(key)));
  const projectMatches = canReadProjects
    ? [{ id: '', name: '全部项目', code: '' }, ...(projects.data ?? [])]
        .filter((project) => `${project.name} ${project.code}`.toLowerCase().includes(key))
    : [];
  const cards = q === keyword ? results.data?.items ?? [] : [];
  const row = 'flex cursor-pointer items-center gap-2 rounded-md px-2.5 py-2 text-sm text-slate-700 data-[selected=true]:bg-slate-100 data-[selected=true]:text-slate-950';
  const group = 'mb-2 [&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:text-slate-500';

  function go(path: string) {
    close();
    navigate(path);
  }

  return (
    <Command label="搜索与跳转" shouldFilter={false}>
      <div className="mb-3 flex items-center gap-2 rounded-lg border border-subtle bg-panel px-3">
        <Search size={16} className="text-slate-500" aria-hidden />
        <Command.Input data-modal-focus value={input} onValueChange={setInput} className="min-w-0 flex-1 bg-transparent py-2.5 text-sm outline-none focus-visible:outline-none" placeholder="输入名称或诊断卡编号…" />
        <kbd className="text-xs text-slate-500">Esc</kbd>
      </div>
      <Command.List className="max-h-[50vh] overflow-auto">
        {pages.length > 0 && <Command.Group heading="页面" className={group}>
          {pages.map(({ path, label, icon: Icon }) => <Command.Item key={path} value={path} className={row} onSelect={() => go(path)}>
            <Icon size={15} aria-hidden />{label}
          </Command.Item>)}
        </Command.Group>}
        {projectMatches.length > 0 && <Command.Group heading="切换项目" className={group}>
          {projectMatches.map((project) => <Command.Item key={project.id} value={`project:${project.id}`} className={row}
            onSelect={() => { selectProject(project.id || null); close(); }}>
            <FolderKanban size={15} aria-hidden /><span className="flex-1 truncate">{project.name}</span>
            {(selected ?? '') === project.id && <span className="text-xs text-slate-500">当前项目</span>}
          </Command.Item>)}
        </Command.Group>}
        {cards.length > 0 && <Command.Group heading="诊断卡" className={group}>
          {cards.map((card) => <Command.Item key={card.id} value={`case:${card.id}`} className={row} onSelect={() => go(`/cases/${card.id}`)}>
            <FileText size={15} aria-hidden /><span className="flex-1 truncate">{card.case_code || card.id}</span>
            <ArrowUpRight size={14} aria-hidden />
          </Command.Item>)}
        </Command.Group>}
        {canReadCases && keyword.length >= 2 && (q !== keyword || results.isFetching) && <p role="status" className="p-2.5 text-sm text-slate-500">正在搜索诊断卡…</p>}
        {results.isError && q === keyword && <p role="alert" className="p-2.5 text-sm text-rose-700">无法搜索诊断卡</p>}
        {!pages.length && !projectMatches.length && !cards.length && q === keyword && !results.isFetching && !results.isError && <Command.Empty className="p-2.5 text-sm text-slate-500">未找到匹配项</Command.Empty>}
      </Command.List>
    </Command>
  );
}
