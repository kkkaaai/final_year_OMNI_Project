import { buildWsUrl } from './client';
import type { Message } from './messages';

export type SocketStatus = 'idle' | 'connecting' | 'open' | 'closed';

export interface ReadyEvent {
  type: 'ready';
}

export interface MessageEvent {
  type: 'message';
  id: string;
  role: Message['role'];
  content: string;
  created_at: string;
}

export type ListeningState = 'started' | 'stopped';

export interface ListeningEvent {
  type: 'listening';
  state: ListeningState;
}

export type ServerEvent = ReadyEvent | MessageEvent | ListeningEvent;

export interface ChatSocketHandlers {
  onStatus: (status: SocketStatus) => void;
  onMessage: (msg: Message) => void;
  onListening: (state: ListeningState) => void;
  onError?: (err: unknown) => void;
}

export interface ChatSocketHandle {
  send: (content: string) => void;
  close: () => void;
  status: () => SocketStatus;
}

/**
 * Thin WebSocket wrapper with 1-second backoff reconnects. The server's
 * `/ws/chat` only needs `{type:"message", content}` frames for now.
 */
export function openChatSocket(token: string, handlers: ChatSocketHandlers): ChatSocketHandle {
  let socket: WebSocket | null = null;
  let status: SocketStatus = 'idle';
  let closed = false;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

  const setStatus = (next: SocketStatus) => {
    status = next;
    handlers.onStatus(next);
  };

  const connect = () => {
    if (closed) return;
    setStatus('connecting');
    const url = buildWsUrl('/ws/chat', { token });
    const ws = new WebSocket(url);
    socket = ws;

    ws.onopen = () => setStatus('open');

    ws.onmessage = (evt) => {
      try {
        const data = JSON.parse(typeof evt.data === 'string' ? evt.data : '') as ServerEvent;
        if (data.type === 'message') {
          handlers.onMessage({
            id: data.id,
            role: data.role,
            content: data.content,
            created_at: data.created_at,
          });
        } else if (data.type === 'listening') {
          handlers.onListening(data.state);
        }
      } catch (err) {
        handlers.onError?.(err);
      }
    };

    ws.onerror = (err) => handlers.onError?.(err);

    ws.onclose = () => {
      setStatus('closed');
      socket = null;
      if (!closed) {
        reconnectTimer = setTimeout(connect, 1000);
      }
    };
  };

  connect();

  return {
    send: (content) => {
      if (socket?.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: 'message', content }));
      }
    },
    close: () => {
      closed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      socket?.close();
    },
    status: () => status,
  };
}
