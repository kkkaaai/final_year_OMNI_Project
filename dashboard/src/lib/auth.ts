'use client';

import { apiRequest } from './api';

const TOKEN_KEY = 'omni-dashboard-jwt';
const USER_KEY = 'omni-dashboard-user';

export interface User {
  id: string;
  email: string;
  name: string | null;
}

export interface TokenResponse {
  token: string;
  user: User;
}

export function getToken(): string | null {
  if (typeof window === 'undefined') return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function getUser(): User | null {
  if (typeof window === 'undefined') return null;
  const raw = window.localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as User;
  } catch {
    return null;
  }
}

export function storeSession(resp: TokenResponse): void {
  window.localStorage.setItem(TOKEN_KEY, resp.token);
  window.localStorage.setItem(USER_KEY, JSON.stringify(resp.user));
}

export function clearSession(): void {
  window.localStorage.removeItem(TOKEN_KEY);
  window.localStorage.removeItem(USER_KEY);
}

export function login(email: string, password: string): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/auth/login', {
    method: 'POST',
    body: { email, password },
  });
}

export function signup(email: string, password: string): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/auth/signup', {
    method: 'POST',
    body: { email, password },
  });
}
