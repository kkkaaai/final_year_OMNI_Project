import { Transport } from './transport/Transport';
import { Transcriber } from './transcription/Transcriber';
import { Router } from './router/Router';
import { PebbleEvent } from '../shared/protocol';
import { TranscriptEvent } from '../shared/transcript';

export interface PebbleServiceDeps {
  transport: Transport;
  transcriber: Transcriber;
  router: Router;
  onPebbleEvent?: (event: PebbleEvent) => void;
}

/**
 * The orchestrator that glues transport → transcription → router together.
 * Components never talk to individual layers; they subscribe to stores that
 * the layers + service update.
 */
export class PebbleService {
  private unsubscribe: (() => void) | null = null;

  constructor(private deps: PebbleServiceDeps) {}

  async start(): Promise<void> {
    this.unsubscribe = this.deps.transport.onEvent((event) => {
      this.deps.onPebbleEvent?.(event);
      if (event.type === 'audio_clip') {
        void this.handleAudioClip(event);
      }
    });
    await this.deps.transport.connect();
  }

  async stop(): Promise<void> {
    this.unsubscribe?.();
    this.unsubscribe = null;
    await this.deps.transport.disconnect();
  }

  get transport(): Transport {
    return this.deps.transport;
  }

  private async handleAudioClip(
    event: Extract<PebbleEvent, { type: 'audio_clip' }>
  ): Promise<void> {
    try {
      const transcript = await this.deps.transcriber.transcribe(event.clip);
      const transcriptEvent: TranscriptEvent = {
        id: cryptoRandomId(),
        transcript,
        clip: event.clip,
        timestamp: Date.now(),
        pressDurationMs: event.pressDurationMs,
      };
      await this.deps.router.route(transcriptEvent);
    } catch (err) {
      // eslint-disable-next-line no-console
      console.error('[PebbleService] clip handling failed', err);
    }
  }
}

function cryptoRandomId(): string {
  // RN's global.crypto may be unavailable in older engines; fallback is fine.
  const g = globalThis as { crypto?: { randomUUID?: () => string } };
  if (g.crypto?.randomUUID) return g.crypto.randomUUID();
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}
