import { GovernanceStatusBar } from '@/components/GovernanceStatusBar';
import { PermissionGate } from '@/components/PermissionGate';
import { lazy, Suspense, useState } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MotionConfig } from 'framer-motion';
import { PageSkeleton } from '@/components/Skeleton';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import AppLayout from '@/components/layout/AppLayout';
import { ErrorBoundary } from '@/components/ErrorBoundary';
import { ToastProvider } from '@/components/Toast';
import { useAuthStore } from '@/store/authStore';

// 懒加载页面（MVP 精简）
const LoginPage = lazy(() => import('@/pages/LoginPage'));
const WorkspacePage = lazy(() => import('@/pages/WorkspacePage'));
// 诊断中心
const MyCardsPage = lazy(() => import('@/pages/MyCardsPage'));
const MyTodosPage = lazy(() => import('@/pages/MyTodosPage'));
const AppealsPage = lazy(() => import('@/pages/AppealsPage'));
const PlansPage = lazy(() => import('@/pages/PlansPage'));
const EscalationsPage = lazy(() => import('@/pages/EscalationsPage'));
// 项目管理
const ProjectsPage = lazy(() => import('@/pages/ProjectsPage'));
const ProjectDetailPage = lazy(() => import('@/pages/ProjectDetailPage'));
const ProjectTemplatesPage = lazy(() => import('@/pages/ProjectTemplatesPage'));
const RunsPage = lazy(() => import('@/pages/RunsPage'));
// 数据与规则
const IngestionPage = lazy(() => import('@/pages/IngestionPage'));
const MetricsPage = lazy(() => import('@/pages/MetricsPage'));
const RulesPage = lazy(() => import('@/pages/RulesPage'));
const DiagnosticTemplatesPage = lazy(() => import('@/pages/DiagnosticTemplatesPage'));
// 治理中心（多项目支撑 2026-07-25）
const StrategiesPage = lazy(() => import('@/pages/StrategiesPage'));
const WorkflowTemplatesPage = lazy(() => import('@/pages/WorkflowTemplatesPage'));
// 系统
const CasesPage = lazy(() => import('@/pages/CasesPage'));
const CaseDetailPage = lazy(() => import('@/pages/CaseDetailPage'));
const WorkflowsPage = lazy(() => import('@/pages/WorkflowsPage'));
const AuditPage = lazy(() => import('@/pages/AuditPage'));

// 受保护布局：检查 token，未登录跳 /login；已登录渲染子路由 Outlet
function ProtectedLayout() {
  const token = useAuthStore((s) => s.token);
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  // AppLayout 内部已渲染 <Outlet />，此处无需再嵌套
  return <SessionLayout key={token} />;
}

function SessionLayout() {
  const [client] = useState(() => new QueryClient({
    defaultOptions: { queries: { staleTime: 30_000, retry: false } },
  }));
  return <QueryClientProvider client={client}><AppLayout /></QueryClientProvider>;
}

export default function App() {
  return (
    <ErrorBoundary>
      <BrowserRouter>
        <ToastProvider>
          <MotionConfig reducedMotion="user">
          <Suspense fallback={<div className="mx-auto max-w-5xl p-6"><PageSkeleton /></div>}>
            <Routes>
              {/* 公开路由 */}
              <Route path="/login" element={<LoginPage />} />

              {/* 受保护路由（统一通过 ProtectedLayout 包裹） */}
              <Route element={<ProtectedLayout />}>
                {/* 首页 = 工作台 */}
                <Route path="/" element={<WorkspacePage />} />
                {/* 诊断中心 */}
                <Route path="/workspace" element={<WorkspacePage />} />
                <Route path="/pilot-readiness" element={
                  <div>
                    <PermissionGate perm="governance:read" fallback={<p>无权查看治理状态。</p>}>
                      <GovernanceStatusBar />
                    </PermissionGate>
                  </div>
                } />
                <Route path="/my-cards" element={<MyCardsPage />} />
                <Route path="/my-todos" element={<MyTodosPage />} />
                <Route path="/appeals" element={<AppealsPage />} />
                <Route path="/plans" element={<PlansPage />} />
                <Route path="/escalations" element={<EscalationsPage />} />
                {/* 项目管理 */}
                <Route path="/projects" element={<ProjectsPage />} />
                <Route path="/projects/:id" element={<ProjectDetailPage />} />
                <Route path="/project-templates" element={<ProjectTemplatesPage />} />
                <Route path="/runs" element={<RunsPage />} />
                {/* 数据与规则 */}
                <Route path="/ingestion" element={<IngestionPage />} />
                <Route path="/metrics" element={<MetricsPage />} />
                <Route path="/rules" element={<RulesPage />} />
                <Route path="/diagnostic-templates" element={<DiagnosticTemplatesPage />} />
                {/* 治理中心（多项目支撑 2026-07-25） */}
                <Route path="/strategies" element={<StrategiesPage />} />
                <Route path="/workflow-templates" element={<WorkflowTemplatesPage />} />
                {/* 系统 */}
                <Route path="/cases" element={<CasesPage />} />
                <Route path="/cases/:id" element={<CaseDetailPage />} />
                <Route path="/workflows" element={<WorkflowsPage />} />
                <Route path="/audit" element={<AuditPage />} />
              </Route>

              {/* 未匹配路由重定向到首页 */}
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
          </MotionConfig>
        </ToastProvider>
      </BrowserRouter>
    </ErrorBoundary>
  );
}
