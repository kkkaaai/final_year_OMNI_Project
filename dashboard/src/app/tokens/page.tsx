'use client';

import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { apiRequest, ApiError, SERVER_URL } from '@/lib/api';
import { clearSession, getToken } from '@/lib/auth';
import { Header } from '@/components/Header';

interface Token {
  id: string;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
}

interface NewToken extends Token {
  token: string;
}

export default function TokensPage() {
  const router = useRouter();
  const [tokens, setTokens] = useState<Token[]>([]);
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [revealed, setRevealed] = useState<NewToken | null>(null);

  const requireAuth = useCallback(() => {
    const token = getToken();
    if (!token) router.replace('/login');
    return token;
  }, [router]);

  const load = useCallback(async () => {
    const jwt = requireAuth();
    if (!jwt) return;
    try {
      const rows = await apiRequest<Token[]>('/api/tokens', { token: jwt });
      setTokens(rows);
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

  const mint = async (e: React.FormEvent) => {
    e.preventDefault();
    const jwt = requireAuth();
    if (!jwt || !name.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const fresh = await apiRequest<NewToken>('/api/tokens', {
        method: 'POST',
        body: { name: name.trim() },
        token: jwt,
      });
      setRevealed(fresh);
      setName('');
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'failed to mint');
    } finally {
      setBusy(false);
    }
  };

  const revoke = async (id: string) => {
    const jwt = requireAuth();
    if (!jwt) return;
    if (!confirm('revoke this token? any script using it will stop working.')) return;
    try {
      await apiRequest(`/api/tokens/${id}`, { method: 'DELETE', token: jwt });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'failed to revoke');
    }
  };

  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      // ignore — browser may block without https on non-localhost
    }
  };

  return (
    <>
      <Header />
      <div className="container">
        <h1>api tokens</h1>
        <p className="muted" style={{ marginTop: 0 }}>
          Use an API token to push messages from your own services into your omni thread.
        </p>

        <div className="card" style={{ marginTop: 24 }}>
          <h3 style={{ marginTop: 0 }}>create a new token</h3>
          <form className="stack" onSubmit={mint}>
            <input
              type="text"
              placeholder="name (e.g. github-webhooks)"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            {error && <p className="error" style={{ margin: 0 }}>{error}</p>}
            <div>
              <button type="submit" disabled={busy || !name.trim()}>
                {busy ? '…' : 'mint token'}
              </button>
            </div>
          </form>
        </div>

        {revealed && (
          <div
            className="card"
            style={{
              marginTop: 16,
              borderColor: 'var(--warmth)',
              background: 'var(--warmth-glow)',
            }}
          >
            <h3 style={{ marginTop: 0 }}>copy this now — it won't be shown again</h3>
            <pre style={{ background: 'var(--white)', border: '1px solid var(--sand)' }}>
              {revealed.token}
            </pre>
            <div className="row" style={{ marginTop: 12 }}>
              <button onClick={() => copy(revealed.token)}>copy</button>
              <button className="ghost" onClick={() => setRevealed(null)}>
                dismiss
              </button>
            </div>
            <p className="muted" style={{ marginTop: 16, marginBottom: 0, fontSize: '0.85rem' }}>
              try it:
            </p>
            <pre style={{ background: 'var(--white)', border: '1px solid var(--sand)', marginTop: 4 }}>
{`curl -X POST ${SERVER_URL}/api/inbound/message \\
  -H "Authorization: Bearer ${revealed.token}" \\
  -H "Content-Type: application/json" \\
  -d '{"content": "hello from my script"}'`}
            </pre>
          </div>
        )}

        <div style={{ marginTop: 40 }}>
          <div className="caption" style={{ marginBottom: 8 }}>your tokens</div>
          {tokens.length === 0 ? (
            <p className="muted">no tokens yet. mint one above.</p>
          ) : (
            <div className="stack">
              {tokens.map((t) => (
                <div key={t.id} className="card row" style={{ justifyContent: 'space-between' }}>
                  <div className="stack" style={{ gap: 4 }}>
                    <strong>{t.name}</strong>
                    <code style={{ fontSize: '0.8rem' }}>{t.prefix}…</code>
                    <span className="muted" style={{ fontSize: '0.8rem' }}>
                      created {new Date(t.created_at).toLocaleString()}
                      {t.last_used_at
                        ? ` · last used ${new Date(t.last_used_at).toLocaleString()}`
                        : ' · never used'}
                    </span>
                  </div>
                  <button className="danger" onClick={() => revoke(t.id)}>
                    revoke
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
