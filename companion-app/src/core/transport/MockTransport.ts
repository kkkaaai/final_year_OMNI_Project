import { Transport, TransportStatus, EventHandler, Unsubscribe } from './Transport';
import { PebbleEvent, PebbleCommand, AudioClip } from '../../shared/protocol';

const SAMPLE_UTTERANCES = [
  'Remind me to pick up flowers before dinner.',
  'Email Alice that I am running ten minutes late.',
  'Meeting with Sarah tomorrow at two in the afternoon.',
  'Note: the pebble firmware latency feels great today.',
  'Add eggs, milk, and sourdough to the grocery list.',
];

const MOCK_SAMPLE_RATE = 16000;
const MOCK_AUDIO_MS = 2400;

export class MockTransport implements Transport {
  private handlers = new Set<EventHandler>();
  private currentStatus: TransportStatus = 'disconnected';
  private utteranceIndex = 0;

  async connect(): Promise<void> {
    this.currentStatus = 'connecting';
    await delay(250);
    this.currentStatus = 'connected';
    this.emit({
      type: 'hello',
      version: 1,
      device: 'Jarvis (mock)',
      fw: '1.0.0-mock',
    });
  }

  async disconnect(): Promise<void> {
    this.currentStatus = 'disconnected';
  }

  onEvent(handler: EventHandler): Unsubscribe {
    this.handlers.add(handler);
    return () => {
      this.handlers.delete(handler);
    };
  }

  async sendCommand(_cmd: PebbleCommand): Promise<void> {
    // no-op for mock
  }

  status(): TransportStatus {
    return this.currentStatus;
  }

  async simulatePress(text?: string): Promise<void> {
    if (this.currentStatus !== 'connected') {
      await this.connect();
    }
    this.emit({ type: 'button_down' });
    await delay(80);
    const transcript = text ?? this.nextSampleUtterance();
    this.emit({
      type: 'audio_clip',
      clip: synthesizeCannedClip(transcript),
      pressDurationMs: MOCK_AUDIO_MS,
    });
    this.emit({ type: 'button_up' });
  }

  private nextSampleUtterance(): string {
    const text = SAMPLE_UTTERANCES[this.utteranceIndex % SAMPLE_UTTERANCES.length];
    this.utteranceIndex += 1;
    return text;
  }

  private emit(event: PebbleEvent) {
    this.handlers.forEach((h) => h(event));
  }
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/**
 * Produces a fake PCM buffer sized plausibly for the given text so the
 * transcription layer has something to pretend to decode.
 */
function synthesizeCannedClip(text: string): AudioClip {
  const durationSec = Math.max(1, text.length / 15);
  const bytes = Math.round(durationSec * MOCK_SAMPLE_RATE * 2);
  const pcm = new Uint8Array(bytes);
  // Tag the buffer with the transcript so MockTranscriber can "recognize" it.
  const encoder = new TextEncoder();
  const tag = encoder.encode(text);
  pcm.set(tag.subarray(0, Math.min(tag.length, pcm.length)));
  return { pcm, sampleRate: MOCK_SAMPLE_RATE, bits: 16, channels: 1 };
}
