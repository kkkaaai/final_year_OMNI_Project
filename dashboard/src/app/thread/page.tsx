'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { apiRequest, ApiError } from '@/lib/api';
import { clearSession, getToken } from '@/lib/auth';
import { Header } from '@/components/Header';

interface Message {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  created_at: string;
}

const POLL_MS = 3000;

export default function ThreadPage() {
  const router = useRouter();
  const [messages, setMessages] = useState<Message[]>([]);
  const bottomRef = useRef<HTMLDivElement>(null);
  const alive = useRef(true);

  const poll = useCallback(async () => {
    const jwt = getToken();
    if (!jwt) {
      router.replace('/login');
      return;
    }
    try {
      const rows = await apiRequest<Message[]>('/messages?limit=100', { token: jwt });
      if (alive.current) setMessages(rows);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearSession();
        router.replace('/login');
      }
    }
  }, [router]);

  useEffect(() => {
    alive.current = true;
    void poll();
    const id = setInterval(poll, POLL_MS);
    return () => {
      alive.current = false;
      clearInterval(id);
    };
  }, [poll]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length]);

  return (
    <>
      <Header />
      <div className="container">
        <h1>thread</h1>
        <p className="muted" style={{ marginTop: 0 }}>
          Everything that's landed in your conversation — from the phone, pebble, or your own API calls.
        </p>
        <div className="stack" style={{ marginTop: 24 }}>
          {messages.length === 0 ? (
            <p className="muted">no messages yet. send something from your phone or via the inbound API.</p>
          ) : (
            messages.map((m) => <Bubble key={m.id} message={m} />)
          )}
          <div ref={bottomRef} />
        </div>
      </div>
    </>
  );
}

function Bubble({ message }: { message: Message }) {
  const isUser = message.role === 'user';
  return (
    <div
      style={{
        display: 'flex',
        justifyContent: isUser ? 'flex-end' : 'flex-start',
      }}
    >
      <div
        className="card"
        style={{
          maxWidth: '78%',
          background: isUser ? 'var(--warmth)' : 'var(--white)',
          color: isUser ? 'var(--white)' : 'var(--night)',
          borderColor: isUser ? 'var(--warmth)' : 'var(--sand)',
          padding: '12px 16px',
          borderBottomRightRadius: isUser ? 4 : 'var(--radius)',
          borderBottomLeftRadius: isUser ? 'var(--radius)' : 4,
        }}
      >
        <div>{message.content}</div>
        <div
          style={{
            marginTop: 6,
            fontSize: '0.7rem',
            opacity: 0.7,
          }}
        >
          {new Date(message.created_at).toLocaleTimeString()}
        </div>
      </div>
    </div>
  );
}
