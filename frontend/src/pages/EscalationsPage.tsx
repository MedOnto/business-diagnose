// /escalations 已并入 /workflows（v6 阶段 C：合并重复入口）
// 保留路径用于旧链接 / 书签 / 权限重定向
import { Navigate } from 'react-router-dom';

export default function EscalationsPage() {
  return <Navigate to="/workflows" replace />;
}
