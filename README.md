# 集团业务诊断体系

> 让每一次业务诊断都可复算、可回放、可追溯。

---

## 目录

- [核心特性](#核心特性)
- [技术栈](#技术栈)
- [项目结构](#项目结构)
- [快速开始](#快速开始)
- [环境变量](#环境变量)
- [演示账号](#演示账号)
- [API 概览](#api-概览)
- [架构要点](#架构要点)
- [测试](#测试)
- [开发命令](#开发命令)

---

## 核心特性

### 4 层规则架构

- **L1 框架**：通用灯色 / PDCA / 质量门禁 / 升级原则
- **L2 域级**：D1 收入 / D2 费用 / D4 活动 / D5 开发
- **L3 项目**：测试素多层级诊断 / 招待费 v4.20 专项
- **L4 沉淀**：从历史案例蒸馏的领域知识（**框架意图能力 / 未来项**，当前不直生效；"知识沉淀"不是流水线第 5 段，详见系统设计文档 §11.3）

冲突优先级：`L1 约束域 > L3 项目 > L2 域 > L1 框架`

### 4 色灯 + SLA

| 灯色 | 含义 | 响应级别 | SLA |
| --- | --- | --- | --- |
| 🟢 绿 | 正常 | — | — |
| 🟡 黄 | 关注 | P2 | — |
| 🔴 红 | 异常 | P0 / P1 | 7 天 |
| ⚫ 黑 | 严重 | P0 | 48 小时 |

### 11 态状态机

```
DRAFT → DATA_READY → DIAGNOSED → PUBLISHED → FEEDBACK_PENDING
     → PLAN_PENDING → APPROVAL_PENDING → IN_PROGRESS
     → REVIEW_PENDING → CLOSED
                                   ↘ PARTIAL / UNRESOLVED / ESCALATED
```

### 3 审批流

| 流 | 路径 | 默认同意 |
| --- | --- | --- |
| C 流 | 代表 → 地区经理 | 2 工作日 |
| A 流 | 地区 → 区域经理 | 2 工作日 |
| B 流 | 区域 → 大区经理 | 2 工作日 |

### 12 域 × 4 圈治理

诊断指标按 4 个能力圈组织（D1 收入 / D2 费用 / D4 活动 / D5 开发），每圈下 3 个子域共 12 域。域组合选择器（`DomainCombPicker`）展示 4 圈 × 12 域的就绪状态：

- **READY**：扫描 `rules/L2/d*_*.yaml` 自动识别，可直接启用
- **RESERVED**：需治理角色审批 + L4 规则回退

合并待办卡（`MergedTodosCard`）按 `subject_id` 聚合待办，按 BLACK=4 / RED=3 / YELLOW=2 / GREEN=1 计算优先级分数，默认展示前 8 个 subject，超载时阀门机制自动隐藏低优先级。

---

## 快速开始

### 前置条件

- Python 3.12+
- Node.js 20+
- npm 10+

### 1. 启动后端

```bash
cd backend

# 创建虚拟环境（可选，建议使用 conda）
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 按需编辑 .env（LLM 配置可选，不配置时自动降级）

# 已有数据库先执行 backend/alembic/README.md 中的升级步骤
# 启动服务（首次启动初始化表结构）
python -m uvicorn main:app --host 0.0.0.0 --port 8080 --reload
```

后端启动后：

- API 服务：http://localhost:8080
- Swagger 文档：http://localhost:8080/docs
- ReDoc 文档：http://localhost:8080/redoc
- 健康检查：http://localhost:8080/health
- Prometheus 指标：http://localhost:8080/metrics

如需重置 Mock 数据：

```bash
cd backend && python -m data.mock.seed
```

### 2. 启动前端

```bash
cd frontend

# 安装依赖
npm install

# 启动开发服务器（默认 8000，绑定 0.0.0.0，局域网可访问；含 /api 代理到 8080）
npm run dev

# 或构建生产版本并预览
npm run build
npm run preview
```

前端启动后：

- 开发模式：http://localhost:8000
- 生产预览：http://localhost:8000
- **局域网访问**：将 `localhost` 替换为本机内网 IP（如 `http://192.168.1.100:8000`）

**构建硬约束**：

- 必须使用 `tsc --noEmit && vite build`，避免 `tsc -b` 在 `src/` 产生 .js 污染
- `tsconfig.json` 保持 `noEmit: true`
- `src/` 目录下不得出现任何 .js 文件

---

## 演示账号

4 个内置 Mock 账号，登录页右下角卡片可一键登录：

| 角色 | 用户名 | 密码 | 权限范围 |
| --- | --- | --- | --- |
| 系统管理员 | `admin` | `admin123` | 全量权限 / 配置与审计 / 治理中心 |
| 区域经理 | `region_mgr` | `region123` | 跨区域汇总 / 审批 B 流 |
| 地区经理 | `district_mgr` | `district123` | 地区诊断 / 审批 A 流 |
| 一线代表 | `rep` | `rep123` | 个人诊断卡 / 申诉 C 流 |

---

## 关键设计决策

| 决策 | 选择 | 理由 |
| --- | --- | --- |
| Agent 架构 | v2 单 `DiagnosticSystemAgent`（5 Advisor Skill） | 平衡能力与复杂度，避免 Agent 爆炸 |
| 诊断编排 | 确定性 `diagnosis_orchestrator`（snapshot→rules→build→ai_enrich→workflow） | 可复算可追溯；live run 直接生成 signal/case，LLM 仅可选增强草稿 |
| 规则引擎 | YAML DSL + simpleeval | 确定性、可复算、可回放，非 `eval` |
| LLM 降级 | 规则结果 + 模板报告 | LLM 不可用时不阻塞业务 |
| 前端状态 | Zustand（非 Redux） | 轻量、TypeScript 友好、无 boilerplate |
| 样式 | Tailwind 4 | 原子化 + 主题扩展，零运行时 |
| 流式 | 原生 EventSource | 简单可靠，无需引入 WebSocket 库 |
| 待办合并 | subject_id 聚合 + 阀门 | 防止任务过载，确保高优先级不被淹没 |
| 域组合 | 4 圈 × 12 域 + READY/RESERVED | 域范围透明化，治理可控 |
| 路由模块 | 渐进式注册 | 模块缺失不阻塞主服务，便于增量交付 |

---

## 测试

后端诊断回归在内存数据库执行，覆盖月份与域、证据归属、复算、幂等、重试和发布事务。

```bash
cd backend
python -m pip install pytest
python -m pytest -q
```

前端使用锁定依赖运行测试及构建。

```bash
cd frontend
npm ci
npm test
npm run build
```

MySQL 新库初始化与旧库迁移步骤见 [数据库迁移](backend/alembic/README.md)。有 `rule:simulate` 权限的用户可通过 `GET /api/v1/runs/diagnostic-runs/{run_id}/replay` 校验新运行的规则输出、域信号和卡片灯色。
