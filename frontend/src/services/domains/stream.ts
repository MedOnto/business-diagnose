// 12. SSE 流（EventSource 不支持 header，token 通过 query 传递）
import { baseURL } from '../http';
import { useAuthStore } from '@/store/authStore';

export const stream = {
  urlForRun: (id: string): string => {
    const token = useAuthStore.getState().token ?? '';
    return `${baseURL}/stream/runs/${id}?token=${encodeURIComponent(token)}`;
  },
  urlForCase: (id: string): string => {
    const token = useAuthStore.getState().token ?? '';
    return `${baseURL}/stream/cases/${id}?token=${encodeURIComponent(token)}`;
  },
  urlForEvents: (): string => {
    const token = useAuthStore.getState().token ?? '';
    return `${baseURL}/stream/events?token=${encodeURIComponent(token)}`;
  },
};
