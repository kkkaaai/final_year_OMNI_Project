'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { clearSession, getUser, type User } from '@/lib/auth';

export function Header() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    setUser(getUser());
  }, []);

  const signOut = () => {
    clearSession();
    router.push('/login');
  };

  return (
    <header
      style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        padding: '20px 24px',
        borderBottom: '1px solid var(--sand)',
      }}
    >
      <div style={{ display: 'flex', gap: 24, alignItems: 'baseline' }}>
        <Link href="/tokens" style={{ fontFamily: 'var(--display)', fontSize: '1.35rem', color: 'var(--night)', fontWeight: 600 }}>
          omni
        </Link>
        {user && (
          <nav style={{ display: 'flex', gap: 18 }}>
            <Link href="/tokens">tokens</Link>
            <Link href="/integrations">integrations</Link>
            <Link href="/thread">thread</Link>
          </nav>
        )}
      </div>
      {user && (
        <div className="row" style={{ gap: 16 }}>
          <span className="muted" style={{ fontSize: '0.9rem' }}>{user.email}</span>
          <button className="ghost" onClick={signOut}>sign out</button>
        </div>
      )}
    </header>
  );
}
