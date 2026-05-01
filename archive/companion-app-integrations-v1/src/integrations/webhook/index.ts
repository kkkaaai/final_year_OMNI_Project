import React from 'react';
import { Integration } from '../types';
import { webhookManifest } from './manifest';
import { sendToWebhook } from './handler';
import { WebhookConfigScreen } from './ConfigScreen';
import { useIntegrationStore } from '../../state/integrationStore';

export const webhookIntegration: Integration = {
  manifest: webhookManifest,
  isReady() {
    return Boolean(useIntegrationStore.getState().webhookConfig.url);
  },
  async authorize() {
    // no-op; webhook has no OAuth
  },
  async handle(event) {
    return sendToWebhook(event, useIntegrationStore.getState().webhookConfig);
  },
  renderConfigScreen() {
    return React.createElement(WebhookConfigScreen);
  },
};
