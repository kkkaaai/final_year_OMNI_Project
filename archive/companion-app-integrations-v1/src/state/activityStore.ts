import { create } from 'zustand';

export interface ActivityEntry {
  id: string;
  timestamp: number;
  transcript: string;
  integrationId: string | null;
  integrationName: string | null;
  memoryWritten: boolean;
  success: boolean;
  userMessage?: string;
  error?: string;
}

interface ActivityState {
  entries: ActivityEntry[];
  addEntry: (entry: ActivityEntry) => void;
  clear: () => void;
}

const MAX_ENTRIES = 100;

export const useActivityStore = create<ActivityState>((set) => ({
  entries: [],
  addEntry: (entry) =>
    set((s) => ({ entries: [entry, ...s.entries].slice(0, MAX_ENTRIES) })),
  clear: () => set({ entries: [] }),
}));
