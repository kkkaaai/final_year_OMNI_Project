import React from 'react';
import { Integration } from '../types';
import { gcalManifest } from './manifest';
import { createEventFromTranscript } from './handler';
import { GCalConfigScreen } from './ConfigScreen';
import { useOAuthStore } from '../../state/oauthStore';
import { connectGoogle, GCAL_SCOPES } from '../../core/auth/googleOAuth';

export const gcalIntegration: Integration = {
  manifest: gcalManifest,
  isReady() {
    const tokens = useOAuthStore.getState().google;
    return Boolean(tokens?.scopes.some((s) => s.endsWith('calendar.events')));
  },
  async authorize() {
    await connectGoogle({ scopes: GCAL_SCOPES });
  },
  async handle(event) {
    return createEventFromTranscript(event);
  },
  renderConfigScreen() {
    return React.createElement(GCalConfigScreen);
  },
};
