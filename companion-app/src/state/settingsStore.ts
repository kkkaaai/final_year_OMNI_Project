import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import { storage } from '../core/storage';

const DEFAULT_SERVER_URL = 'https://omni-brain.fly.dev';

interface SettingsState {
  serverUrl: string;
  setServerUrl: (url: string) => void;
  resetServerUrl: () => void;
}

export const useSettingsStore = create<SettingsState>()(
  persist(
    (set) => ({
      serverUrl: DEFAULT_SERVER_URL,
      setServerUrl: (serverUrl) => set({ serverUrl }),
      resetServerUrl: () => set({ serverUrl: DEFAULT_SERVER_URL }),
    }),
    {
      name: 'omni-settings',
      storage: createJSONStorage(() => storage),
      partialize: (s) => ({ serverUrl: s.serverUrl }),
    },
  ),
);

export { DEFAULT_SERVER_URL };
