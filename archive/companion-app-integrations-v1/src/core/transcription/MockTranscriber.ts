import { AudioClip } from '../../shared/protocol';
import { Transcriber } from './Transcriber';

/**
 * Pulls the text tag MockTransport embedded in the first bytes of the PCM
 * buffer. Real transports will skip this class entirely.
 */
export class MockTranscriber implements Transcriber {
  readonly id = 'mock';

  async transcribe(clip: AudioClip): Promise<string> {
    await delay(120);
    const decoder = new TextDecoder();
    const raw = decoder.decode(clip.pcm);
    const text = raw.split('\0')[0].trim();
    return text || '(empty)';
  }
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
