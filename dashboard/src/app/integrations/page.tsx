'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { apiRequest, ApiError } from '@/lib/api';
import { clearSession, getToken } from '@/lib/auth';
import { Header } from '@/components/Header';

type AuthType = 'none' | 'api_key' | 'oauth';
type Transport = 'streamable_http' | 'sse';

interface Integration {
  id: string;
  name: string;
  slug: string;
  server_url: string;
  transport: Transport;
  auth_type: AuthType;
  status: 'active' | 'error' | 'disabled';
  status_detail: string | null;
  tool_count: number;
  created_at: string;
  last_tools_fetched_at: string | null;
}

export default function IntegrationsPage() {
  const router = useRouter();
  const params = useSearchParams();
  const [items, setItems] = useState<Integration[]>([]);
  const [name, setName] = useState('');
  const [serverUrl, setServerUrl] = useState('https://mcp.notion.com/mcp');
  const [transport, setTransport] = useState<Transport>('streamable_http');
  const [authType, setAuthType] = useState<AuthType>('oauth');
  const [authValue, setAuthValue] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const popupRef = useRef<Window | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const requireAuth = useCallback(() => {
    const jwt = getToken();
    if (!jwt) router.replace('/login');
    return jwt;
  }, [router]);

  const load = useCallback(async () => {
    const jwt = requireAuth();
    if (!jwt) return;
    try {
      const rows = await apiRequest<Integration[]>('/api/integrations', { token: jwt });
      setItems(rows);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearSession();
        router.replace('/login');
      }
    }
  }, [requireAuth, router]);

  useEffect(() => {
    void load();
  }, [load]);

  // Auto-toast when callback page redirects back with ?connected=<id>
  useEffect(() => {
    const connectedId = params.get('connected');
    if (connectedId) {
      setToast('integration connected');
      void load();
      const t = setTimeout(() => setToast(null), 3500);
      return () => clearTimeout(t);
    }
  }, [params, load]);

  const startOAuth = useCallback(
    async (integrationId: string) => {
      const jwt = requireAuth();
      if (!jwt) return;
      try {
        const { auth_url } = await apiRequest<{ auth_url: string; state: string }>(
          `/api/integrations/${integrationId}/oauth/start`,
          { method: 'POST', token: jwt },
        );
        popupRef.current = window.open(auth_url, 'omni-oauth', 'width=520,height=720');
        if (!popupRef.current) {
          setError('pop-up blocked — allow popups for this site and try again');
          return;
        }
        // Poll the integration's status. When it flips to active OR the popup
        // closes, refresh the list.
        if (pollRef.current) clearInterval(pollRef.current);
        let elapsed = 0;
        pollRef.current = setInterval(async () => {
          elapsed += 1500;
          if (popupRef.current && popupRef.current.closed) {
            clearInterval(pollRef.current!);
            pollRef.current = null;
            await load();
            return;
          }
          if (elapsed > 5 * 60 * 1000) {
            clearInterval(pollRef.current!);
            pollRef.current = null;
            return;
          }
          try {
            const rows = await apiRequest<Integration[]>('/api/integrations', { token: jwt });
            const me = rows.find((r) => r.id === integrationId);
            if (me && (me.status === 'active' || me.status === 'error')) {
              clearInterval(pollRef.current!);
              pollRef.current = null;
              setItems(rows);
              if (me.status === 'active') {
                setToast(`${me.name} connected`);
                setTimeout(() => setToast(null), 3500);
              }
              popupRef.current?.close();
            }
          } catch {
            // poll quietly
          }
        }, 1500);
      } catch (err) {
        setError(err instanceof ApiError ? err.detail : 'oauth start failed');
      }
    },
    [requireAuth, load],
  );

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    const jwt = requireAuth();
    if (!jwt) return;
    setBusy(true);
    setError(null);
    try {
      const created = await apiRequest<Integration>('/api/integrations', {
        method: 'POST',
        token: jwt,
        body: {
          name: name.trim(),
          server_url: serverUrl.trim(),
          transport,
          auth_type: authType,
          auth_value: authType === 'api_key' ? authValue : null,
        },
      });
      setName('');
      setAuthValue('');
      await load();
      // For OAuth integrations the server creates a row but doesn't yet have
      // tokens — kick off the auth flow.
      if (created.auth_type === 'oauth') {
        await startOAuth(created.id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'failed to add');
    } finally {
      setBusy(false);
    }
  };

  const refresh = async (id: string) => {
    const jwt = requireAuth();
    if (!jwt) return;
    try {
      await apiRequest(`/api/integrations/${id}/refresh`, { method: 'POST', token: jwt });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'refresh failed');
    }
  };

  const remove = async (id: string) => {
    const jwt = requireAuth();
    if (!jwt) return;
    if (!confirm('remove this integration? the agent will lose access to its tools.')) return;
    try {
      await apiRequest(`/api/integrations/${id}`, { method: 'DELETE', token: jwt });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'remove failed');
    }
  };

  const canAdd = name.trim().length > 0 && serverUrl.trim().length > 0 && !busy;

  return (
    <>
      <Header />
      <div className="container">
        <h1>integrations</h1>
        <p className="muted" style={{ marginTop: 0 }}>
          Connect MCP servers so your omni agent can call their tools. Any MCP server
          reachable over HTTPS works — your own, open-source, first-party.
        </p>

        {toast && (
          <div className="card" style={{ marginTop: 16, borderColor: 'var(--warmth)', background: 'var(--warmth-glow)' }}>
            {toast}
          </div>
        )}

        <div className="card" style={{ marginTop: 24 }}>
          <h3 style={{ marginTop: 0 }}>add an integration</h3>
          <form className="stack" onSubmit={add}>
            <div className="stack" style={{ gap: 4 }}>
              <label className="caption">name</label>
              <input
                type="text"
                placeholder="notion"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <div className="stack" style={{ gap: 4 }}>
              <label className="caption">mcp server url</label>
              <input
                type="text"
                placeholder="https://mcp.notion.com/mcp"
                value={serverUrl}
                onChange={(e) => setServerUrl(e.target.value)}
              />
            </div>
            <div className="stack" style={{ gap: 4 }}>
              <label className="caption">transport</label>
              <select
                value={transport}
                onChange={(e) => setTransport(e.target.value as Transport)}
                style={{
                  background: 'var(--white)',
                  border: '1px solid var(--sand)',
                  borderRadius: 'var(--radius-sm)',
                  padding: '10px 12px',
                }}
              >
                <option value="streamable_http">streamable HTTP (most servers)</option>
                <option value="sse">SSE (older spec — OMNI Memory, legacy servers)</option>
              </select>
            </div>
            <div className="stack" style={{ gap: 4 }}>
              <label className="caption">auth</label>
              <select
                value={authType}
                onChange={(e) => setAuthType(e.target.value as AuthType)}
                style={{
                  background: 'var(--white)',
                  border: '1px solid var(--sand)',
                  borderRadius: 'var(--radius-sm)',
                  padding: '10px 12px',
                }}
              >
                <option value="oauth">oauth (Notion, Linear, etc.)</option>
                <option value="api_key">api key (Bearer)</option>
                <option value="none">none — open server</option>
              </select>
            </div>
            {authType === 'api_key' && (
              <div className="stack" style={{ gap: 4 }}>
                <label className="caption">api key</label>
                <input
                  type="password"
                  placeholder="stored encrypted"
                  value={authValue}
                  onChange={(e) => setAuthValue(e.target.value)}
                />
              </div>
            )}
            {error && <p className="error" style={{ margin: 0 }}>{error}</p>}
            <div>
              <button type="submit" disabled={!canAdd}>
                {busy ? '…' : authType === 'oauth' ? 'add + connect' : 'add'}
              </button>
            </div>
          </form>
        </div>

        <div style={{ marginTop: 40 }}>
          <div className="caption" style={{ marginBottom: 8 }}>connected</div>
          {items.length === 0 ? (
            <p className="muted">no integrations yet. add Notion above, or try the weather demo from examples/mcp-weather.</p>
          ) : (
            <div className="stack">
              {items.map((i) => (
                <div key={i.id} className="card">
                  <div className="row" style={{ justifyContent: 'space-between', alignItems: 'flex-start' }}>
                    <div className="stack" style={{ gap: 4 }}>
                      <strong>{i.name}</strong>
                      <code style={{ fontSize: '0.8rem' }}>{i.server_url}</code>
                      <span className="muted" style={{ fontSize: '0.8rem' }}>
                        {labelForAuth(i.auth_type)}
                        {' · '}
                        <StatusPill status={i.status} />
                        {' · '}
                        {i.tool_count} {i.tool_count === 1 ? 'tool' : 'tools'}
                      </span>
                      {i.status_detail && (
                        <span className="error" style={{ fontSize: '0.8rem' }}>{i.status_detail}</span>
                      )}
                    </div>
                    <div className="row" style={{ gap: 8 }}>
                      {i.auth_type === 'oauth' && i.status !== 'active' && (
                        <button onClick={() => startOAuth(i.id)}>connect</button>
                      )}
                      <button className="ghost" onClick={() => refresh(i.id)}>refresh</button>
                      <button className="danger" onClick={() => remove(i.id)}>remove</button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}

function labelForAuth(t: AuthType): string {
  if (t === 'oauth') return 'oauth';
  if (t === 'api_key') return 'api key';
  return 'no auth';
}

function StatusPill({ status }: { status: Integration['status'] }) {
  const color =
    status === 'active' ? 'var(--warmth)' : status === 'error' ? 'var(--danger)' : 'var(--stone)';
  return <span style={{ color, fontWeight: 600 }}>{status}</span>;
}
