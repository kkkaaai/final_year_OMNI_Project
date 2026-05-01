import { Integration } from './types';
import { webhookIntegration } from './webhook';
import { gmailIntegration } from './gmail';
import { gcalIntegration } from './gcal';

export const integrationRegistry: Record<string, Integration> = {
  [webhookIntegration.manifest.id]: webhookIntegration,
  [gmailIntegration.manifest.id]: gmailIntegration,
  [gcalIntegration.manifest.id]: gcalIntegration,
};

export const allIntegrations = (): Integration[] => Object.values(integrationRegistry);

export const findIntegration = (id: string | null | undefined): Integration | null =>
  id ? integrationRegistry[id] ?? null : null;
