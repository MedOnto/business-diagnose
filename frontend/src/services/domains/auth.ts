// 1. 认证
import { post, get } from '../http';
import type { LoginRequest, LoginResponse, User } from '@/types';

export const auth = {
  login: (req: LoginRequest) => post<LoginResponse>('/auth/login', req),
  me: () => get<User>('/auth/me'),
  refresh: () => post<LoginResponse>('/auth/refresh'),
};
