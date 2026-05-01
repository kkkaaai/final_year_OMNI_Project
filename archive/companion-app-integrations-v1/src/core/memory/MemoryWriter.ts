import { TranscriptEvent } from '../../shared/transcript';

export interface MemoryWriter {
  readonly id: string;
  write(event: TranscriptEvent): Promise<void>;
}

/**
 * Local stub until the OMNI-Memory HTTP endpoint exists. Logs to console
 * so we can see the substrate at work; swapped for an HTTP writer in Slice 4.
 */
export class LocalMemoryWriter implements MemoryWriter {
  readonly id = 'omni-memory-local';

  async write(event: TranscriptEvent): Promise<void> {
    // eslint-disable-next-line no-console
    console.log('[OMNI-Memory]', event.timestamp, event.transcript);
  }
}
