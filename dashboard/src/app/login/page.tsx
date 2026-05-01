'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { ApiError } from '@/lib/api';
import { login, signup, storeSession } from '@/lib/auth';

type Mode = 'login' | 'signup';

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const canSubmit = email.trim().length > 0 && password.length >= 8 && !busy;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const fn = mode === 'login' ? login : signup;
      const resp = await fn(email.trim(), password);
      storeSession(resp);
      router.replace('/tokens');
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'something went wrong');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="container" style={{ maxWidth: 420, paddingTop: 120 }}>
      <div className="stack" style={{ alignItems: 'center', marginBottom: 40 }}>
        <h1 style={{ margin: 0 }}>omni</h1>
        <p className="muted" style={{ margin: 0 }}>
          {mode === 'login' ? 'sign in to your dashboard' : 'create your dashboard account'}
        </p>
      </div>
      <form className="stack" onSubmit={submit}>
        <input
          type="email"
          placeholder="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <input
          type="password"
          placeholder="password (≥ 8 chars)"
          autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        {error && <p className="error" style={{ margin: 0 }}>{error}</p>}
        <button type="submit" disabled={!canSubmit}>
          {busy ? '…' : mode === 'login' ? 'sign in' : 'create account'}
        </button>
        <button
          type="button"
          className="ghost"
          onClick={() => {
            setError(null);
            setMode(mode === 'login' ? 'signup' : 'login');
          }}
        >
          {mode === 'login' ? 'need an account?' : 'already have an account?'}
        </button>
      </form>
    </div>
  );
}
