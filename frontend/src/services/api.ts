// 集团业务诊断系统 - API 服务层（barrel）
//
// 按域拆分：每个业务域独立为 src/services/domains/<name>.ts，
// 本文件仅做聚合再导出，保证历史 `import { api } from '@/services/api'` 不变。
// 新增接口时请优先放入对应 domain 模块，而非在本文件追加。
//
// 直接按域引用（推荐）：import { cases } from '@/services/domains/cases';
// 统一引用（兼容）：   import { api } from '@/services/api';

import { auth } from './domains/auth';
import { projects } from './domains/projects';
import { metrics } from './domains/metrics';
import { rules } from './domains/rules';
import { ingestion } from './domains/ingestion';
import { runs } from './domains/runs';
import { cases } from './domains/cases';
import { workflows } from './domains/workflows';
import { dashboard } from './domains/dashboard';
import { audit } from './domains/audit';
import { reports } from './domains/reports';
import { stream } from './domains/stream';
import { workspace } from './domains/workspace';
import { governance } from './domains/governance';
import { personJourney } from './domains/personJourney';
import { tasks } from './domains/tasks';
import { plugins } from './domains/plugins';
import { advisor } from './domains/advisor';
import { strategies } from './domains/strategies';
import { workflowTemplates } from './domains/workflowTemplates';

// 同时把底层 HTTP 能力再导出，便于扩展（历史 api.ts 也曾导出 axiosInstance / put / del）
export { axiosInstance, get, post, put, patch, del, baseURL } from './http';

// 统一导出 api 对象
const api = {
  auth,
  projects,
  metrics,
  rules,
  ingestion,
  runs,
  cases,
  workflows,
  dashboard,
  audit,
  reports,
  stream,
  workspace,
  governance,
  personJourney,
  tasks,
  plugins,
  advisor,
  strategies,
  workflowTemplates,
};

export { api };
export default api;
