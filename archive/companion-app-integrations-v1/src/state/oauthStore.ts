import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import { storage } from '../core/storage';

export type OAuthProvider = 'google';

export interface OAuthTokens {
  accessToken: string;
  refreshToken?: string;
  expiresAt: number; // epoch ms
  scopes: string[];
}

interface OAuthState {
  google: OAuthTokens | null;
  googleClientId: string;
  setTokens: (provider: OAuthProvider, tokens: OAuthTokens | null) => void;
  setGoogleClientId: (id: string) => void;
}

export const useOAuthStore = create<OAuthState>()(
  persist(
    (set) => ({
      google: null,
      googleClientId: '',
      setTokens: (provider, tokens) =>
        set(() => ({
          [provider]: tokens,
        })),
      setGoogleClientId: (googleClientId) => set({ googleClientId }),
    }),
    {
      name: 'omni-oauth',
      storage: createJSONStorage(() => storage),
      partialize: (s) => ({
        google: s.google,
        googleClientId: s.googleClientId,
      }),
    }
  )
);

export function hasValidGoogleToken(): boolean {
  const tokens = useOAuthStore.getState().google;
  if (!tokens) return false;
  return tokens.expiresAt > Date.now() + 30_000;
}

export function getGoogleAccessToken(): string | null {
  const tokens = useOAuthStore.getState().google;
  if (!tokens) return null;
  return tokens.accessToken;
}
