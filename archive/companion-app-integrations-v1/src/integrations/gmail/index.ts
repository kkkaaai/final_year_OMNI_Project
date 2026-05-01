import React from 'react';
import { Integration } from '../types';
import { gmailManifest } from './manifest';
import { draftFromTranscript } from './handler';
import { GmailConfigScreen } from './ConfigScreen';
import { useOAuthStore } from '../../state/oauthStore';
import { connectGoogle, GMAIL_SCOPES } from '../../core/auth/googleOAuth';

export const gmailIntegration: Integration = {
  manifest: gmailManifest,
  isReady() {
    const tokens = useOAuthStore.getState().google;
    return Boolean(tokens?.scopes.some((s) => s.endsWith('gmail.compose')));
  },
  async authorize() {
    await connectGoogle({ scopes: GMAIL_SCOPES });
  },
  async handle(event) {
    return draftFromTranscript(event);
  },
  renderConfigScreen() {
    return React.createElement(GmailConfigScreen);
  },
};
