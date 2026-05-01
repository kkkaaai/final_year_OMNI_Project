import { AudioClip } from '../../shared/protocol';
import { Transcriber } from './Transcriber';
import { pcmToWavBytes } from '../audio/wavEncoder';

const GROQ_ENDPOINT = 'https://api.groq.com/openai/v1/audio/transcriptions';
const DEFAULT_MODEL = 'whisper-large-v3-turbo';

export interface GroqTranscriberOptions {
  apiKey: string;
  model?: string;
  language?: string;
}

export class GroqTranscriber implements Transcriber {
  readonly id = 'groq';
  private readonly apiKey: string;
  private readonly model: string;
  private readonly language: string | undefined;

  constructor({ apiKey, model = DEFAULT_MODEL, language }: GroqTranscriberOptions) {
    this.apiKey = apiKey;
    this.model = model;
    this.language = language;
  }

  async transcribe(clip: AudioClip): Promise<string> {
    if (!this.apiKey) {
      throw new Error('Groq API key not set (Settings → Transcription)');
    }

    const wavBytes = pcmToWavBytes(clip);
    const blob = new Blob([new Uint8Array(wavBytes)], { type: 'audio/wav' });

    const form = new FormData();
    form.append('file', blob, 'clip.wav');
    form.append('model', this.model);
    form.append('response_format', 'json');
    if (this.language) form.append('language', this.language);

    const response = await fetch(GROQ_ENDPOINT, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${this.apiKey}`,
      },
      body: form,
    });

    if (!response.ok) {
      const body = await response.text().catch(() => '');
      throw new Error(`Groq ${response.status}: ${body.slice(0, 200)}`);
    }

    const data = (await response.json()) as { text?: string };
    return (data.text ?? '').trim();
  }
}
