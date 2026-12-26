// 集团业务诊断 - 登录页
// 左右分栏：左侧品牌展示（深色渐变 + 特性列表），右侧登录表单 + Mock 账号
import { useState, type FormEvent } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  LogIn,
  Shield,
  User,
  AlertCircle,
  Eye,
  EyeOff,
  Loader2,
  Activity,
  Layers,
  GitBranch,
  type LucideIcon,
} from 'lucide-react';
import { useAuthStore } from '@/store/authStore';
import { api } from '@/services/api';

// 4 个 Mock 账号
interface MockAccount {
  username: string;
  password: string;
  label: string;
  desc: string;
  icon: LucideIcon;
  accent: string; // 左侧色条
  bg: string; // 卡片背景
  iconBg: string; // 图标圆背景
  iconColor: string;
}

const MOCK_ACCOUNTS: MockAccount[] = [
  {
    username: 'admin',
    password: 'admin123',
    label: '系统管理员',
    desc: '全量权限 / 配置与审计',
    icon: Shield,
    accent: 'bg-slate-800',
    bg: 'hover:bg-slate-50 border-slate-200',
    iconBg: 'bg-slate-100',
    iconColor: 'text-slate-700',
  },
  {
    username: 'region_mgr',
    password: 'region123',
    label: '大区经理',
    desc: '跨区域汇总 / 审批 B 流',
    icon: GitBranch,
    accent: 'bg-blue-600',
    bg: 'hover:bg-blue-50 border-blue-200',
    iconBg: 'bg-blue-100',
    iconColor: 'text-blue-700',
  },
  {
    username: 'district_mgr',
    password: 'district123',
    label: '地区经理',
    desc: '地区诊断 / 审批 A 流',
    icon: Layers,
    accent: 'bg-emerald-600',
    bg: 'hover:bg-emerald-50 border-emerald-200',
    iconBg: 'bg-emerald-100',
    iconColor: 'text-emerald-700',
  },
  {
    username: 'rep',
    password: 'rep123',
    label: '一线代表',
    desc: '个人诊断卡 / 申诉 C 流',
    icon: User,
    accent: 'bg-amber-500',
    bg: 'hover:bg-amber-50 border-amber-200',
    iconBg: 'bg-amber-100',
    iconColor: 'text-amber-700',
  },
];

// 左侧品牌区特性列表
const FEATURES: { icon: LucideIcon; title: string; desc: string }[] = [
  {
    icon: Activity,
    title: '8 Agent 诊断编排',
    desc: 'LangGraph 多智能体协同，跨域根因穿透',
  },
  {
    icon: Layers,
    title: '4 层规则架构',
    desc: 'L1 框架 / L2 域级 / L3 项目 / L4 沉淀',
  },
  {
    icon: Shield,
    title: '4 色灯 + SLA',
    desc: '绿/黄/红/黑 + P0/P1/P2 响应级别',
  },
  {
    icon: GitBranch,
    title: '11 态状态机',
    desc: '从 DRAFT 到 CLOSED 全流程可追溯',
  },
];

export default function LoginPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const login = useAuthStore((s) => s.login);

  // 表单状态
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPwd, setShowPwd] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // 登录后跳转目标（支持 redirect 参数）
  const redirectTo = searchParams.get('redirect') ?? '/';

  // 执行登录请求
  async function doLogin(user: string, pwd: string) {
    setLoading(true);
    setError(null);
    try {
      const res = await api.auth.login({ username: user, password: pwd });
      login(res.access_token, res.user);
      navigate(redirectTo, { replace: true });
    } catch {
      setError('登录失败');
    } finally {
      setLoading(false);
    }
  }

  // 一键登录
  function handleMockLogin(account: MockAccount) {
    setUsername(account.username);
    setPassword(account.password);
    void doLogin(account.username, account.password);
  }

  // 表单提交
  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    void doLogin(username, password);
  }

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* ============ 左侧品牌展示区（≥lg 显示） ============ */}
      <div className="hidden lg:flex lg:w-[52%] xl:w-[48%] relative overflow-hidden bg-slate-900">
        {/* 渐变叠加层 */}
        <div
          className="absolute inset-0"
          style={{
            background:
              'radial-gradient(circle at 20% 20%, rgba(59,130,246,0.35) 0%, transparent 45%), radial-gradient(circle at 80% 80%, rgba(16,185,129,0.25) 0%, transparent 50%), linear-gradient(135deg, #0f172a 0%, #1e293b 100%)',
          }}
        />
        {/* 网格纹理 */}
        <div
          className="absolute inset-0 opacity-[0.07]"
          style={{
            backgroundImage:
              'linear-gradient(to right, white 1px, transparent 1px), linear-gradient(to bottom, white 1px, transparent 1px)',
            backgroundSize: '48px 48px',
          }}
        />

        {/* 内容 */}
        <div className="relative z-10 flex flex-col justify-between p-12 xl:p-16 text-white w-full">
          {/* 顶部 Logo + 系统名 */}
          <div className="flex items-center gap-3">
            <div className="flex items-center justify-center w-11 h-11 rounded-xl bg-white/10 backdrop-blur-sm border border-white/20">
              <Activity className="h-6 w-6 text-blue-300" />
            </div>
            <div>
              <div className="text-base font-semibold tracking-wide">
                业务诊断体系
              </div>
              <div className="text-xs text-slate-400 mt-0.5">
                Business Diagnosis Platform
              </div>
            </div>
          </div>

          {/* 中部主标题 */}
          <div className="space-y-5">
            <h1 className="text-4xl xl:text-5xl font-bold leading-tight tracking-tight">
              让每一次
              <br />
              <span className="bg-gradient-to-r from-blue-300 to-emerald-300 bg-clip-text text-transparent">
                业务诊断
              </span>
              都可复算、可回放、可追溯
            </h1>
            <p className="text-slate-300 text-sm xl:text-base leading-relaxed max-w-md">
              企业级 AI Agent 平台，融合 8 个智能体、4 层规则、4 色灯与 11 态状态机，
              覆盖代表/地区/区域/大区四层级院内业务全链路诊断。
            </p>

            {/* 特性列表 */}
            <div className="grid grid-cols-2 gap-3 pt-4 max-w-lg">
              {FEATURES.map((f) => {
                const Icon = f.icon;
                return (
                  <div
                    key={f.title}
                    className="flex items-start gap-3 p-3 rounded-lg bg-white/5 backdrop-blur-sm border border-white/10"
                  >
                    <Icon className="h-5 w-5 text-blue-300 shrink-0 mt-0.5" />
                    <div className="min-w-0">
                      <div className="text-xs font-medium text-white">
                        {f.title}
                      </div>
                      <div className="text-[11px] text-slate-400 mt-0.5 leading-relaxed">
                        {f.desc}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* 底部版本信息 */}
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Q3 MVP · v1.0.0</span>
            <span className="flex items-center gap-2">
              <span className="inline-block w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
              系统运行中
            </span>
          </div>
        </div>
      </div>

      {/* ============ 右侧登录表单区 ============ */}
      <div className="flex-1 flex items-center justify-center p-6 sm:p-10">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, ease: 'easeOut' }}
          className="w-full max-w-md"
        >
          {/* 移动端 Logo（lg 以下显示） */}
          <div className="lg:hidden flex items-center justify-center gap-2.5 mb-8">
            <div className="flex items-center justify-center w-10 h-10 rounded-xl bg-slate-900 text-white">
              <Activity className="h-5 w-5" />
            </div>
            <span className="text-base font-semibold text-slate-800">
              集团业务诊断
            </span>
          </div>

          {/* 标题 */}
          <div className="mb-8">
            <h2 className="text-2xl font-bold text-slate-900">
              {'登录'}
            </h2>
            <p className="text-sm text-slate-500 mt-1.5">
              欢迎回来，请使用您的账号登录平台
            </p>
          </div>

          {/* 错误提示 */}
          <AnimatePresence>
            {error && (
              <motion.div
                initial={{ opacity: 0, y: -8, height: 0 }}
                animate={{ opacity: 1, y: 0, height: 'auto' }}
                exit={{ opacity: 0, y: -8, height: 0 }}
                className="mb-4 flex items-center gap-2 px-3.5 py-2.5 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700"
              >
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{error}</span>
              </motion.div>
            )}
          </AnimatePresence>

          {/* 表单 */}
          <form onSubmit={handleSubmit} className="space-y-5">
            <div>
              <label
                htmlFor="login-username"
                className="block text-xs font-semibold text-slate-700 mb-1.5 uppercase tracking-wider"
              >
                {'用户名'}
              </label>
              <div className="relative group">
                <User className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400 group-focus-within:text-blue-600 transition-colors" />
                <input
                  id="login-username"
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  autoComplete="username"
                  required
                  className="w-full pl-10 pr-3 py-2.5 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 focus:bg-white transition-all"
                  placeholder="请输入用户名"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="login-password"
                className="block text-xs font-semibold text-slate-700 mb-1.5 uppercase tracking-wider"
              >
                {'密码'}
              </label>
              <div className="relative group">
                <Shield className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400 group-focus-within:text-blue-600 transition-colors" />
                <input
                  id="login-password"
                  type={showPwd ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                  required
                  className="w-full pl-10 pr-10 py-2.5 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 focus:bg-white transition-all"
                  placeholder="请输入密码"
                />
                <button
                  type="button"
                  onClick={() => setShowPwd((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 transition-colors p-0.5"
                  tabIndex={-1}
                  aria-label={showPwd ? '隐藏密码' : '显示密码'}
                >
                  {showPwd ? (
                    <EyeOff className="h-4 w-4" />
                  ) : (
                    <Eye className="h-4 w-4" />
                  )}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full inline-flex items-center justify-center gap-2 bg-slate-900 hover:bg-slate-800 active:scale-[0.99] disabled:bg-slate-300 disabled:cursor-not-allowed text-white text-sm font-medium py-3 rounded-lg transition-all shadow-sm hover:shadow-md"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  {'加载中'}
                </>
              ) : (
                <>
                  <LogIn className="h-4 w-4" />
                  {'登录'}
                </>
              )}
            </button>
          </form>

          {/* 分隔线 */}
          <div className="my-6 flex items-center gap-3">
            <div className="flex-1 h-px bg-slate-200" />
            <span className="text-[11px] text-slate-400 uppercase tracking-wider">
              演示账号一键登录
            </span>
            <div className="flex-1 h-px bg-slate-200" />
          </div>

          {/* Mock 账号 */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {MOCK_ACCOUNTS.map((acc, idx) => {
              const Icon = acc.icon;
              return (
                <motion.button
                  key={acc.username}
                  type="button"
                  onClick={() => handleMockLogin(acc)}
                  disabled={loading}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.1 + idx * 0.05, duration: 0.3 }}
                  whileHover={{ y: -2 }}
                  whileTap={{ scale: 0.98 }}
                  className={`group relative overflow-hidden flex items-center gap-3 p-3 border rounded-lg text-left transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${acc.bg}`}
                >
                  {/* 左侧色条 */}
                  <span
                    className={`absolute left-0 top-0 bottom-0 w-1 ${acc.accent}`}
                  />
                  <div
                    className={`flex items-center justify-center w-9 h-9 rounded-lg shrink-0 ${acc.iconBg}`}
                  >
                    <Icon className={`h-4.5 w-4.5 ${acc.iconColor}`} />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-semibold text-slate-800 truncate">
                      {acc.label}
                    </div>
                    <div className="text-[11px] text-slate-500 truncate mt-0.5">
                      {acc.desc}
                    </div>
                  </div>
                </motion.button>
              );
            })}
          </div>

          {/* 底部提示 */}
          <p className="mt-6 text-center text-[11px] text-slate-400">
            点击演示账号可直接体验对应角色权限 · 仅供内部测试使用
          </p>
        </motion.div>
      </div>
    </div>
  );
}
