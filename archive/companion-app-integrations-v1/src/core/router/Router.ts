import { TranscriptEvent, HandleResult } from '../../shared/transcript';
import { MemoryWriter } from '../memory/MemoryWriter';
import { Integration } from '../../integrations/types';

export interface RoutedResult {
  event: TranscriptEvent;
  integrationId: string | null;
  integrationName: string | null;
  memoryWritten: boolean;
  handleResult: HandleResult | null;
}

export interface RouterDeps {
  memoryWriter: MemoryWriter;
  getActiveIntegration: () => Integration | null;
  onResult: (result: RoutedResult) => void;
}

export class Router {
  constructor(private deps: RouterDeps) {}

  async route(event: TranscriptEvent): Promise<void> {
    const active = this.deps.getActiveIntegration();

    const [handleResult, memoryWritten] = await Promise.all([
      this.runIntegration(active, event),
      this.runMemory(event),
    ]);

    this.deps.onResult({
      event,
      integrationId: active?.manifest.id ?? null,
      integrationName: active?.manifest.name ?? null,
      memoryWritten,
      handleResult,
    });
  }

  private async runIntegration(
    integration: Integration | null,
    event: TranscriptEvent
  ): Promise<HandleResult | null> {
    if (!integration) return null;
    if (!integration.isReady()) {
      return {
        success: false,
        error: `${integration.manifest.name} is not configured`,
      };
    }
    try {
      return await integration.handle(event);
    } catch (err) {
      return {
        success: false,
        error: err instanceof Error ? err.message : String(err),
      };
    }
  }

  private async runMemory(event: TranscriptEvent): Promise<boolean> {
    try {
      await this.deps.memoryWriter.write(event);
      return true;
    } catch (err) {
      // eslint-disable-next-line no-console
      console.warn('[Router] memory write failed', err);
      return false;
    }
  }
}
