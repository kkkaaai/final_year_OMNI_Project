import { AudioClip } from './protocol';

export interface TranscriptEvent {
  id: string;
  transcript: string;
  clip: AudioClip;
  timestamp: number;
  pressDurationMs: number;
}

export interface HandleResult {
  success: boolean;
  userMessage?: string;
  error?: string;
}
