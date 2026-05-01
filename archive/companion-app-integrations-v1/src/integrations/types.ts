import { ReactNode } from 'react';
import { TranscriptEvent, HandleResult } from '../shared/transcript';

export interface IntegrationManifest {
  id: string;
  name: string;
  description: string;
  icon?: string;
  requiresAuth: boolean;
  author?: string;
}

export interface Integration {
  readonly manifest: IntegrationManifest;
  isReady(): boolean;
  authorize(): Promise<void>;
  handle(event: TranscriptEvent): Promise<HandleResult>;
  /**
   * Rendered inside IntegrationDetail. Returns the integration's settings UI.
   * Implementations should use `useIntegrationStore` to read/write their config.
   */
  renderConfigScreen(): ReactNode;
}

export { TranscriptEvent, HandleResult };
