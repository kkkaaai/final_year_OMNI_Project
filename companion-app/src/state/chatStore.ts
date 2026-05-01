import { create } from 'zustand';
import { listMessages, type Message } from '../api/messages';
import { openChatSocket, type ChatSocketHandle, type SocketStatus } from '../api/chatSocket';
import { useAuthStore } from './authStore';

interface ChatState {
  messages: Message[];
  socketStatus: SocketStatus;
  listening: boolean;
  loading: boolean;
  error: string | null;
  connect: () => void;
  disconnect: () => void;
  sendMessage: (content: string) => void;
  loadHistory: () => Promise<void>;
  reset: () => void;
}

let socket: ChatSocketHandle | null = null;

function upsert(messages: Message[], next: Message): Message[] {
  if (messages.some((m) => m.id === next.id)) return messages;
  return [...messages, next];
}

export const useChatStore = create<ChatState>((set, get) => ({
  messages: [],
  socketStatus: 'idle',
  listening: false,
  loading: false,
  error: null,

  connect: () => {
    const token = useAuthStore.getState().token;
    if (!token || socket) return;

    socket = openChatSocket(token, {
      onStatus: (socketStatus) => set({ socketStatus }),
      onMessage: (msg) => set({ messages: upsert(get().messages, msg) }),
      onListening: (state) => set({ listening: state === 'started' }),
      onError: (err) => set({ error: err instanceof Error ? err.message : 'socket error' }),
    });
  },

  disconnect: () => {
    socket?.close();
    socket = null;
    set({ socketStatus: 'idle', listening: false });
  },

  sendMessage: (content) => {
    const trimmed = content.trim();
    if (!trimmed) return;
    socket?.send(trimmed);
  },

  loadHistory: async () => {
    if (!useAuthStore.getState().token) return;
    set({ loading: true, error: null });
    try {
      const history = await listMessages({ limit: 100 });
      set({ messages: history, loading: false });
    } catch (err) {
      set({ loading: false, error: err instanceof Error ? err.message : 'failed to load history' });
    }
  },

  reset: () => {
    socket?.close();
    socket = null;
    set({ messages: [], socketStatus: 'idle', listening: false, loading: false, error: null });
  },
}));
