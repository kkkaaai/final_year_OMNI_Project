import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import { storage } from '../core/storage';
import { WebhookConfig, defaultWebhookConfig } from '../integrations/webhook/config';

interface IntegrationState {
  activeId: string | null;
  installedIds: string[];
  webhookConfig: WebhookConfig;
  setActive: (id: string | null) => void;
  install: (id: string) => void;
  uninstall: (id: string) => void;
  setWebhookConfig: (config: WebhookConfig) => void;
}

export const useIntegrationStore = create<IntegrationState>()(
  persist(
    (set) => ({
      activeId: 'webhook',
      installedIds: ['webhook'],
      webhookConfig: defaultWebhookConfig,
      setActive: (id) => set({ activeId: id }),
      install: (id) =>
        set((s) => ({
          installedIds: s.installedIds.includes(id) ? s.installedIds : [...s.installedIds, id],
        })),
      uninstall: (id) =>
        set((s) => ({
          installedIds: s.installedIds.filter((x) => x !== id),
          activeId: s.activeId === id ? null : s.activeId,
        })),
      setWebhookConfig: (webhookConfig) => set({ webhookConfig }),
    }),
    {
      name: 'omni-integrations',
      storage: createJSONStorage(() => storage),
      partialize: (s) => ({
        activeId: s.activeId,
        installedIds: s.installedIds,
        webhookConfig: s.webhookConfig,
      }),
    }
  )
);
