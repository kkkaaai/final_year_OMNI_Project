import { apiRequest } from './client';

export interface User {
  id: string;
  email: string;
  name: string | null;
}

export interface TokenResponse {
  token: string;
  user: User;
}

export function signup(email: string, password: string, name?: string): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/auth/signup', {
    method: 'POST',
    auth: false,
    body: { email, password, name },
  });
}

export function login(email: string, password: string): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/auth/login', {
    method: 'POST',
    auth: false,
    body: { email, password },
  });
}
