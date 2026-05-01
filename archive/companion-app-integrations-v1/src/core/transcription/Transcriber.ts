import { AudioClip } from '../../shared/protocol';

export interface Transcriber {
  readonly id: string;
  transcribe(clip: AudioClip): Promise<string>;
}
