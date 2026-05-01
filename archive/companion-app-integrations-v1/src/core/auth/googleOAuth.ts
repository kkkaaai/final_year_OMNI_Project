import * as AuthSession from 'expo-auth-session';
import * as WebBrowser from 'expo-web-browser';
import { useOAuthStore, OAuthTokens } from '../../state/oauthStore';

WebBrowser.maybeCompleteAuthSession();

const DISCOVERY = {
  authorizationEndpoint: 'https://accounts.google.com/o/oauth2/v2/auth',
  tokenEndpoint: 'https://oauth2.googleapis.com/token',
  revocationEndpoint: 'https://oauth2.googleapis.com/revoke',
};

export const GMAIL_SCOPES = [
  'https://www.googleapis.com/auth/gmail.compose',
  'openid',
  'email',
];

export const GCAL_SCOPES = [
  'https://www.googleapis.com/auth/calendar.events',
  'openid',
  'email',
];

export interface GoogleAuthOptions {
  scopes: string[];
}

export async function connectGoogle(options: GoogleAuthOptions): Promise<OAuthTokens> {
  const { googleClientId } = useOAuthStore.getState();
  if (!googleClientId) {
    throw new Error('Google client ID not set. Open an integration and paste it first.');
  }

  const redirectUri = AuthSession.makeRedirectUri({ scheme: 'omni' });

  const request = new AuthSession.AuthRequest({
    clientId: googleClientId,
    scopes: unique([...options.scopes]),
    redirectUri,
    responseType: AuthSession.ResponseType.Code,
    usePKCE: true,
    extraParams: {
      access_type: 'offline',
      prompt: 'consent',
    },
  });

  await request.makeAuthUrlAsync(DISCOVERY);
  const result = await request.promptAsync(DISCOVERY);

  if (result.type !== 'success' || !result.params.code) {
    throw new Error(`Google sign-in cancelled or failed (${result.type})`);
  }

  const exchange = await AuthSession.exchangeCodeAsync(
    {
      clientId: googleClientId,
      code: result.params.code,
      redirectUri,
      extraParams: request.codeVerifier ? { code_verifier: request.codeVerifier } : undefined,
    },
    DISCOVERY
  );

  const tokens = tokenResponseToStored(exchange, options.scopes);
  mergeTokens(tokens);
  return tokens;
}

export async function refreshGoogle(): Promise<OAuthTokens> {
  const { google, googleClientId } = useOAuthStore.getState();
  if (!google?.refreshToken) {
    throw new Error('No Google refresh token; please reconnect.');
  }
  if (!googleClientId) {
    throw new Error('Google client ID not set.');
  }

  const exchange = await AuthSession.refreshAsync(
    {
      clientId: googleClientId,
      refreshToken: google.refreshToken,
    },
    DISCOVERY
  );

  const refreshed = tokenResponseToStored(exchange, google.scopes);
  // refresh response may omit refresh_token; preserve the existing one
  if (!refreshed.refreshToken) {
    refreshed.refreshToken = google.refreshToken;
  }
  mergeTokens(refreshed);
  return refreshed;
}

/**
 * Returns a non-expired access token, refreshing if needed. Throws if the user
 * hasn't connected Google at all.
 */
export async function ensureGoogleAccessToken(): Promise<string> {
  const tokens = useOAuthStore.getState().google;
  if (!tokens) throw new Error('Google not connected.');
  if (tokens.expiresAt > Date.now() + 30_000) return tokens.accessToken;
  const refreshed = await refreshGoogle();
  return refreshed.accessToken;
}

export function isGoogleConnected(): boolean {
  return useOAuthStore.getState().google !== null;
}

export function disconnectGoogle(): void {
  useOAuthStore.getState().setTokens('google', null);
}

// --- internals ---

function tokenResponseToStored(
  response: AuthSession.TokenResponse,
  requestedScopes: string[]
): OAuthTokens {
  const issuedAt = response.issuedAt ?? Math.floor(Date.now() / 1000);
  const expiresIn = response.expiresIn ?? 3600;
  const scopes = response.scope ? response.scope.split(/\s+/) : requestedScopes;
  return {
    accessToken: response.accessToken,
    refreshToken: response.refreshToken,
    expiresAt: (issuedAt + expiresIn) * 1000,
    scopes,
  };
}

function mergeTokens(next: OAuthTokens): void {
  const existing = useOAuthStore.getState().google;
  const scopes = unique([...(existing?.scopes ?? []), ...next.scopes]);
  useOAuthStore.getState().setTokens('google', { ...next, scopes });
}

function unique<T>(xs: T[]): T[] {
  return Array.from(new Set(xs));
}
