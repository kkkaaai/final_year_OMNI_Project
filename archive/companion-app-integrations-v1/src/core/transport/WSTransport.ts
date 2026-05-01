import { Transport, TransportStatus, EventHandler, Unsubscribe } from './Transport';
import { PebbleEvent, PebbleCommand } from '../../shared/protocol';
import { base64Decode } from '../audio/base64';

/**
 * Talks to the Mac-side dev bridge (`companion-app/bridge-dev/ws_bridge.py`)
 * over WebSocket. Gives the phone real pebble audio while BLE is still blocked.
 *
 * Wire format is JSON, one message per event. See `bridge-dev/README.md §Protocol`.
 */
export class WSTransport implements Transport {
  private ws: WebSocket | null = null;
  private handlers = new Set<EventHandler>();
  private currentStatus: TransportStatus = 'disconnected';
  private closeRequested = false;

  constructor(private readonly url: string) {}

  async connect(): Promise<void> {
    if (this.currentStatus === 'connected' || this.currentStatus === 'connecting') return;
    this.currentStatus = 'connecting';
    this.closeRequested = false;

    return new Promise<void>((resolve, reject) => {
      let settled = false;
      const ws = new WebSocket(this.url);

      ws.onopen = () => {
        this.ws = ws;
        this.currentStatus = 'connected';
        settled = true;
        resolve();
      };
      ws.onmessage = (ev: MessageEvent) => {
        const raw = typeof ev.data === 'string' ? ev.data : '';
        if (!raw) return;
        const parsed = safeParse(raw);
        if (!parsed) return;
        const event = normalizeEvent(parsed);
        if (event) this.emit(event);
      };
      ws.onerror = () => {
        if (!settled) {
          settled = true;
          this.currentStatus = 'disconnected';
          reject(new Error(`WebSocket failed to connect at ${this.url}`));
        }
      };
      ws.onclose = () => {
        this.ws = null;
        this.currentStatus = 'disconnected';
        if (!this.closeRequested) {
          this.emit({ type: 'error', message: 'bridge disconnected' });
        }
      };
    });
  }

  async disconnect(): Promise<void> {
    this.closeRequested = true;
    this.ws?.close();
    this.ws = null;
    this.currentStatus = 'disconnected';
  }

  onEvent(handler: EventHandler): Unsubscribe {
    this.handlers.add(handler);
    return () => {
      this.handlers.delete(handler);
    };
  }

  async sendCommand(cmd: PebbleCommand): Promise<void> {
    if (!this.ws || this.currentStatus !== 'connected') return;
    this.ws.send(JSON.stringify(cmd));
  }

  status(): TransportStatus {
    return this.currentStatus;
  }

  private emit(event: PebbleEvent) {
    this.handlers.forEach((h) => h(event));
  }
}

function safeParse(raw: string): Record<string, unknown> | null {
  try {
    const v = JSON.parse(raw);
    return v && typeof v === 'object' ? (v as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

function normalizeEvent(msg: Record<string, unknown>): PebbleEvent | null {
  switch (msg.type) {
    case 'hello':
      return {
        type: 'hello',
        version: Number(msg.version ?? 1),
        device: String(msg.device ?? 'pebble'),
        fw: String(msg.fw ?? ''),
      };
    case 'button_down':
      return { type: 'button_down' };
    case 'button_up':
      return { type: 'button_up' };
    case 'max_duration':
      return { type: 'max_duration' };
    case 'error':
      return { type: 'error', message: String(msg.message ?? '') };
    case 'audio_clip': {
      const clip = msg.clip as
        | { pcmB64?: string; sampleRate?: number; bits?: number; channels?: number }
        | undefined;
      if (!clip?.pcmB64) return null;
      return {
        type: 'audio_clip',
        clip: {
          pcm: base64Decode(clip.pcmB64),
          sampleRate: Number(clip.sampleRate ?? 16000),
          bits: Number(clip.bits ?? 16),
          channels: Number(clip.channels ?? 1),
        },
        pressDurationMs: Number(msg.pressDurationMs ?? 0),
      };
    }
    default:
      return null;
  }
}
