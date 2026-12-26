// 集团业务诊断系统 - HTTP 传输层
// 所有 domain 模块共享同一个 axios 实例与通用封装（get/post/put/patch/del）。
// api.ts 作为 barrel 再导出本模块，保证历史 `import { api }` 不变。
import axios, {
  type AxiosInstance,
  type AxiosRequestConfig,
  type AxiosResponse,
  type InternalAxiosRequestConfig,
} from 'axios';
import { useAuthStore } from '@/store/authStore';
import { showToast } from '@/components/Toast';

// 从 Vite 环境变量读取 API 基础地址
// 默认使用相对路径 /api/v1，由 Vite dev/preview 代理转发到后端（避免跨域）
// 生产部署时可通过 VITE_API_BASE_URL 指定完整地址
export const baseURL: string =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '/api/v1';

// 创建 axios 实例
export const axiosInstance: AxiosInstance = axios.create({
  baseURL,
  timeout: 30_000, // 30s 超时
  headers: {
    'Content-Type': 'application/json',
  },
});

// 请求拦截器：从 authStore 读取 token 并注入 Authorization Bearer
// 注意：直接调用 useAuthStore.getState() 是非 React 方式读取最新值，
// 避免 authStore 与 api 模块的循环引用问题。
axiosInstance.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = useAuthStore.getState().token;
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// 响应拦截器：401/403/422/500/网络错误 → 全局 toast 反馈
axiosInstance.interceptors.response.use(
  (response: AxiosResponse) => response,
  (error) => {
    const status = error?.response?.status;
    if (!error.response) {
      // 网络错误：断网 / CORS / 超时
      showToast('网络异常，请检查连接', 'error');
    } else if (status === 401) {
      // 401：未登录或登录失效 → 登出 + toast + 跳登录
      useAuthStore.getState().logout();
      showToast('登录已失效，请重新登录', 'warning');
      if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
        window.location.href = '/login';
      }
    } else if (status === 403) {
      showToast('无权访问此资源', 'error');
    } else if (status === 422) {
      const detail = error.response?.data?.detail;
      showToast(typeof detail === 'string' ? detail : '参数错误', 'warning');
    } else if (status >= 500) {
      showToast('服务异常，请稍后再试', 'error');
    }
    return Promise.reject(error);
  }
);

// 通用 GET 封装（泛型）
export async function get<T>(url: string, config?: AxiosRequestConfig): Promise<T> {
  const res = await axiosInstance.get<T>(url, config);
  return res.data;
}

// 通用 POST 封装（泛型）
export async function post<T>(url: string, body?: unknown, config?: AxiosRequestConfig): Promise<T> {
  const res = await axiosInstance.post<T>(url, body, config);
  return res.data;
}

// 通用 PUT 封装（泛型）
export async function put<T>(url: string, body?: unknown, config?: AxiosRequestConfig): Promise<T> {
  const res = await axiosInstance.put<T>(url, body, config);
  return res.data;
}

// 通用 PATCH 封装（泛型）— P2 §4.7 阶段验收引入
export async function patch<T>(url: string, body?: unknown, config?: AxiosRequestConfig): Promise<T> {
  const res = await axiosInstance.patch<T>(url, body, config);
  return res.data;
}

// 通用 DELETE 封装（泛型）
export async function del<T>(url: string, config?: AxiosRequestConfig): Promise<T> {
  const res = await axiosInstance.delete<T>(url, config);
  return res.data;
}
