import { apiRequest } from './client';

export type MessageRole = 'user' | 'assistant' | 'system';

export interface Message {
  id: string;
  role: MessageRole;
  content: string;
  created_at: string;
}

export function listMessages(opts: { limit?: number; before?: string } = {}): Promise<Message[]> {
  return apiRequest<Message[]>('/messages', {
    query: { limit: opts.limit, before: opts.before },
  });
}
