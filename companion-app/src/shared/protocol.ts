export const PROTOCOL_VERSION = 1;

export interface AudioFormat {
  sampleRate: number;
  bits: number;
  channels: number;
}

export interface AudioClip extends AudioFormat {
  pcm: Uint8Array;
}

export type PebbleEvent =
  | { type: 'hello'; version: number; device: string; fw: string }
  | { type: 'button_down' }
  | { type: 'button_up' }
  | { type: 'audio_clip'; clip: AudioClip; pressDurationMs: number }
  | { type: 'max_duration' }
  | { type: 'error'; message: string };

export type HapticPattern = 'short' | 'long' | 'triple';
export type LedPattern = 'pulse' | 'solid' | 'off';

export type PebbleCommand =
  | { type: 'haptic'; pattern: HapticPattern }
  | { type: 'led'; color: string; pattern: LedPattern };
