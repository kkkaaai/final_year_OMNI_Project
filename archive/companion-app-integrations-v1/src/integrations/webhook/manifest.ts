import { IntegrationManifest } from '../types';

export const webhookManifest: IntegrationManifest = {
  id: 'webhook',
  name: 'Custom webhook',
  description: 'Pipe every transcript to any HTTPS endpoint you control.',
  requiresAuth: false,
  author: 'OMNI',
};
