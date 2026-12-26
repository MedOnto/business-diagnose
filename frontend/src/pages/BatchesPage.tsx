// /batches 已并入 /ingestion（v6 阶段 C：合并重复入口）
// 保留路径用于旧链接 / 书签 / 权限重定向，访问即跳到数据接入
import { Navigate } from 'react-router-dom';

export default function BatchesPage() {
  return <Navigate to="/ingestion" replace />;
}
