import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import { storage } from '../core/storage';
import { login as apiLogin, signup as apiSignup, type User } from '../api/auth';
import { ApiError } from '../api/client';

export type AuthStatus = 'signedOut' | 'signedIn';

interface AuthState {
  status: AuthStatus;
  token: string | null;
  user: User | null;
  error: string | null;
  busy: boolean;
  signup: (email: string, password: string, name?: string) => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  signOut: () => void;
  clearError: () => void;
}

function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.detail;
  if (err instanceof Error) return err.message;
  return 'something went wrong';
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      status: 'signedOut',
      token: null,
      user: null,
      error: null,
      busy: false,

      signup: async (email, password, name) => {
        set({ busy: true, error: null });
        try {
          const { token, user } = await apiSignup(email, password, name);
          set({ status: 'signedIn', token, user, busy: false });
        } catch (err) {
          set({ busy: false, error: errorMessage(err) });
          throw err;
        }
      },

      login: async (email, password) => {
        set({ busy: true, error: null });
        try {
          const { token, user } = await apiLogin(email, password);
          set({ status: 'signedIn', token, user, busy: false });
        } catch (err) {
          set({ busy: false, error: errorMessage(err) });
          throw err;
        }
      },

      signOut: () => set({ status: 'signedOut', token: null, user: null, error: null }),
      clearError: () => set({ error: null }),
    }),
    {
      name: 'omni-auth',
      storage: createJSONStorage(() => storage),
      partialize: (s) => ({ status: s.status, token: s.token, user: s.user }),
    },
  ),
);
