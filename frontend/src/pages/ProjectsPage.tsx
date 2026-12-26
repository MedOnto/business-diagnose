import { useQuery, useQueryClient } from '@tanstack/react-query';
import { PageHeader } from '@/components/layout/PageHeader';
import { Modal } from '@/components/Modal';
// 集团业务诊断 - 项目管理页
// 项目列表 + 创建项目 / 创建版本 Modal
import {
  useState,
  type FormEvent,
  type ReactNode,
} from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Plus, GitBranch, FileText, Eye } from 'lucide-react';
import { api } from '@/services/api';
import { Skeleton } from '@/components/Skeleton';
import { PermissionGate } from '@/components/PermissionGate';
import type { Project } from '@/types';

// 项目状态徽章
function statusBadgeClass(status: string): string {
  switch (status) {
    case 'ACTIVE':
      return 'bg-green-50 text-green-700 border-green-200';
    case 'ARCHIVED':
      return 'bg-slate-100 text-slate-600 border-slate-200';
    case 'DRAFT':
    default:
      return 'bg-yellow-50 text-yellow-700 border-yellow-200';
  }
}

// 创建项目表单数据
interface CreateProjectForm {
  code: string;
  name: string;
  owner: string;
  domain_scope: string;
  lifecycle: string;
  description: string;
}

const EMPTY_PROJECT_FORM: CreateProjectForm = {
  code: '',
  name: '',
  owner: '',
  domain_scope: 'D1',
  lifecycle: 'monthly',
  description: '',
};

// 创建版本表单数据
interface CreateVersionForm {
  version: string;
  ten_field_spec: string;
}

const EMPTY_VERSION_FORM: CreateVersionForm = {
  version: '',
  ten_field_spec: '{\n  "fields": {}\n}',
};

export default function ProjectsPage() {
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ['projects'], queryFn: () => api.projects.list() });
  const projects = query.data ?? [];
  const loading = query.isPending;
  const error = query.isError ? '加载项目列表失败' : null;

  // Modal 状态
  const [createOpen, setCreateOpen] = useState(false);
  const [versionTarget, setVersionTarget] = useState<Project | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // 表单数据
  const [projectForm, setProjectForm] = useState<CreateProjectForm>(EMPTY_PROJECT_FORM);
  const [versionForm, setVersionForm] = useState<CreateVersionForm>(EMPTY_VERSION_FORM);

  // 打开创建项目
  function openCreate() {
    setProjectForm(EMPTY_PROJECT_FORM);
    setFormError(null);
    setCreateOpen(true);
  }

  // 打开创建版本
  function openCreateVersion(project: Project) {
    setVersionTarget(project);
    setVersionForm(EMPTY_VERSION_FORM);
    setFormError(null);
  }

  // 提交创建项目
  async function submitProject(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setFormError(null);
    try {
      await api.projects.create({ ...projectForm });
      setCreateOpen(false);
      await queryClient.invalidateQueries({ queryKey: ['projects'] });
    } catch {
      setFormError('创建项目失败，请检查字段或编码是否重复');
    } finally {
      setSubmitting(false);
    }
  }

  // 提交创建版本
  async function submitVersion(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!versionTarget) return;
    // 校验 ten_field_spec JSON 格式
    let spec: Record<string, unknown> | string = versionForm.ten_field_spec;
    try {
      spec = JSON.parse(versionForm.ten_field_spec) as Record<string, unknown>;
    } catch {
      // 解析失败则按字符串传递
      spec = versionForm.ten_field_spec;
    }
    setSubmitting(true);
    setFormError(null);
    try {
      await api.projects.createVersion(versionTarget.id, {
        project_id: versionTarget.id,
        version: versionForm.version,
        ten_field_spec: spec,
      });
      setVersionTarget(null);
      await queryClient.invalidateQueries({ queryKey: ['projects'] });
    } catch {
      setFormError('创建版本失败');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-4">
      <PageHeader title="项目" actions={
        <PermissionGate perm="project:create">
          <button
            type="button"
            onClick={openCreate}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm text-white bg-blue-600 hover:bg-blue-700 rounded-md transition"
          >
            <Plus className="h-4 w-4" />
            创建项目
          </button>
        </PermissionGate>
      } />

      {/* 错误提示 */}
      {error && (
        <div className="px-4 py-3 bg-red-50 border border-red-200 rounded-md text-sm text-red-700">
          {error}
        </div>
      )}

      {/* 项目列表 */}
      {loading ? (
        <Skeleton variant="card" height={320} />
      ) : (
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-white rounded-lg border border-slate-200 shadow-sm overflow-hidden"
        >
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200">
              <thead className="bg-slate-50">
                <tr>
                  <Th>编码</Th>
                  <Th>名称</Th>
                  <Th>负责人</Th>
                  <Th>域</Th>
                  <Th>生命周期</Th>
                  <Th>状态</Th>
                  <Th>创建时间</Th>
                  <Th className="text-right">操作</Th>
                </tr>
              </thead>
              <tbody className="bg-white divide-y divide-slate-100">
                {projects.length === 0 ? (
                  <tr>
                    <td
                      colSpan={8}
                      className="px-4 py-8 text-center text-sm text-slate-400"
                    >
                      暂无数据
                    </td>
                  </tr>
                ) : (
                  projects.map((p) => (
                    <tr key={p.id} className="hover:bg-slate-50">
                      <Td>
                        <Link
                          to={`/projects/${p.id}`}
                          className="font-mono text-xs text-blue-600 hover:text-blue-800 hover:underline"
                        >
                          {p.code}
                        </Link>
                      </Td>
                      <Td>
                        <Link
                          to={`/projects/${p.id}`}
                          className="text-sm font-medium text-slate-800 hover:text-blue-600 hover:underline"
                        >
                          {p.name}
                        </Link>
                        {p.description && (
                          <div className="text-xs text-slate-400 truncate max-w-xs">
                            {p.description}
                          </div>
                        )}
                      </Td>
                      <Td>{p.owner ?? '—'}</Td>
                      <Td>
                        <span className="text-xs text-slate-600">
                          {p.domain_scope ?? '—'}
                        </span>
                      </Td>
                      <Td>
                        <span className="text-xs text-slate-600">
                          {p.lifecycle ?? '—'}
                        </span>
                      </Td>
                      <Td>
                        <span
                          className={`text-xs px-2 py-0.5 border rounded-full ${statusBadgeClass(
                            p.status
                          )}`}
                        >
                          {p.status}
                        </span>
                      </Td>
                      <Td>
                        <span className="text-xs text-slate-500">
                          {p.created_at
                            ? new Date(p.created_at).toLocaleDateString()
                            : '—'}
                        </span>
                      </Td>
                      <Td>
                        <div className="flex items-center justify-end gap-3">
                          <Link
                            to={`/projects/${p.id}`}
                            className="inline-flex items-center gap-1 text-xs text-slate-600 hover:text-blue-600 transition"
                            title="查看项目详情（4 Tab：总览/5段流水线/诊断卡/知识沉淀）"
                          >
                            <Eye className="h-3.5 w-3.5" />
                            详情
                          </Link>
                          <button
                            type="button"
                            className="inline-flex items-center gap-1 text-xs text-slate-600 hover:text-blue-600 transition"
                            onClick={() => openCreateVersion(p)}
                          >
                            <GitBranch className="h-3.5 w-3.5" />
                            版本
                          </button>
                        </div>
                      </Td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </motion.div>
      )}

      {/* 创建项目 Modal */}
      {createOpen && (
        <Modal
          title="创建项目"
          onClose={() => setCreateOpen(false)}
        >
          <form onSubmit={submitProject} className="space-y-4">
            {formError && (
              <div className="px-3 py-2 bg-red-50 border border-red-200 rounded-md text-xs text-red-700">
                {formError}
              </div>
            )}
            <Field label="编码" required>
              <input
                type="text"
                required
                value={projectForm.code}
                onChange={(e) =>
                  setProjectForm((f) => ({ ...f, code: e.target.value }))
                }
                className={INPUT_CLS}
                placeholder="例如 PROJ-2025-Q3"
              />
            </Field>
            <Field label="名称" required>
              <input
                type="text"
                required
                value={projectForm.name}
                onChange={(e) =>
                  setProjectForm((f) => ({ ...f, name: e.target.value }))
                }
                className={INPUT_CLS}
              />
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="负责人">
                <input
                  type="text"
                  value={projectForm.owner}
                  onChange={(e) =>
                    setProjectForm((f) => ({ ...f, owner: e.target.value }))
                  }
                  className={INPUT_CLS}
                />
              </Field>
              <Field label="域 (domain_scope)">
                <select
                  value={projectForm.domain_scope}
                  onChange={(e) =>
                    setProjectForm((f) => ({
                      ...f,
                      domain_scope: e.target.value,
                    }))
                  }
                  className={INPUT_CLS}
                >
                  <option value="D1">D1</option>
                  <option value="D2">D2</option>
                  <option value="D4">D4</option>
                  <option value="D5">D5</option>
                  <option value="ENT">ENT</option>
                </select>
              </Field>
            </div>
            <Field label="生命周期 (lifecycle)">
              <select
                value={projectForm.lifecycle}
                onChange={(e) =>
                  setProjectForm((f) => ({ ...f, lifecycle: e.target.value }))
                }
                className={INPUT_CLS}
              >
                <option value="monthly">monthly</option>
                <option value="quarterly">quarterly</option>
                <option value="annual">annual</option>
                <option value="ad-hoc">ad-hoc</option>
              </select>
            </Field>
            <Field label="描述">
              <textarea
                rows={3}
                value={projectForm.description}
                onChange={(e) =>
                  setProjectForm((f) => ({ ...f, description: e.target.value }))
                }
                className={INPUT_CLS}
              />
            </Field>
            <ModalActions
              loading={submitting}
              onCancel={() => setCreateOpen(false)}
              submitLabel="确认"
            />
          </form>
        </Modal>
      )}

      {/* 创建版本 Modal */}
      {versionTarget && (
        <Modal
          title={`版本 · ${versionTarget.code}`}
          onClose={() => setVersionTarget(null)}
        >
          <form onSubmit={submitVersion} className="space-y-4">
            {formError && (
              <div className="px-3 py-2 bg-red-50 border border-red-200 rounded-md text-xs text-red-700">
                {formError}
              </div>
            )}
            <div className="flex items-center gap-2 text-sm text-slate-600">
              <FileText className="h-4 w-4 text-slate-400" />
              <span>所属项目：</span>
              <span className="font-medium text-slate-800">
                {versionTarget.name}
              </span>
            </div>
            <Field label="版本" required>
              <input
                type="text"
                required
                value={versionForm.version}
                onChange={(e) =>
                  setVersionForm((f) => ({ ...f, version: e.target.value }))
                }
                className={INPUT_CLS}
                placeholder="v1.0.0"
              />
            </Field>
            <Field label="十字段规格" required>
              <textarea
                rows={10}
                required
                value={versionForm.ten_field_spec}
                onChange={(e) =>
                  setVersionForm((f) => ({
                    ...f,
                    ten_field_spec: e.target.value,
                  }))
                }
                className={`${INPUT_CLS} font-mono text-xs`}
              />
              <p className="text-xs text-slate-400 mt-1">
                请输入 JSON 格式的十字段规格定义
              </p>
            </Field>
            <ModalActions
              loading={submitting}
              onCancel={() => setVersionTarget(null)}
              submitLabel="确认"
            />
          </form>
        </Modal>
      )}
    </div>
  );
}

// ===== 通用小组件 =====

const INPUT_CLS =
  'w-full px-3 py-2 text-sm border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent';

function Th({
  children,
  className = '',
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <th
      scope="col"
      className={`px-4 py-3 text-left text-xs font-medium text-slate-500 uppercase tracking-wider ${className}`}
    >
      {children}
    </th>
  );
}

function Td({
  children,
  className = '',
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <td className={`px-4 py-3 text-sm text-slate-700 ${className}`}>{children}</td>
  );
}

function Field({
  label,
  required,
  children,
}: {
  label: string;
  required?: boolean;
  children: ReactNode;
}) {
  return (
    <div>
      <label className="block text-xs font-medium text-slate-600 mb-1">
        {label}
        {required && <span className="text-red-500 ml-0.5">*</span>}
      </label>
      {children}
    </div>
  );
}


function ModalActions({
  loading,
  onCancel,
  submitLabel,
}: {
  loading: boolean;
  onCancel: () => void;
  submitLabel: string;
}) {
  return (
    <div className="flex items-center justify-end gap-2 pt-2">
      <button
        type="button"
        onClick={onCancel}
        className="px-3 py-1.5 text-sm text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 transition"
      >
        取消
      </button>
      <button
        type="submit"
        disabled={loading}
        className="px-3 py-1.5 text-sm text-white bg-blue-600 hover:bg-blue-700 disabled:bg-slate-300 rounded-md transition"
      >
        {loading ? '加载中' : submitLabel}
      </button>
    </div>
  );
}
