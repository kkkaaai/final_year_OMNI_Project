import { TranscriptEvent, HandleResult } from '../../shared/transcript';
import { WebhookConfig } from './config';

export async function sendToWebhook(
  event: TranscriptEvent,
  config: WebhookConfig
): Promise<HandleResult> {
  if (!config.url) {
    return { success: false, error: 'Webhook URL not set' };
  }

  const body = {
    id: event.id,
    transcript: event.transcript,
    timestamp: event.timestamp,
    pressDurationMs: event.pressDurationMs,
    audio: {
      sampleRate: event.clip.sampleRate,
      bits: event.clip.bits,
      channels: event.clip.channels,
    },
  };

  try {
    const response = await fetch(config.url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(config.authHeader ? { Authorization: config.authHeader } : {}),
      },
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      return {
        success: false,
        error: `Webhook responded ${response.status}`,
      };
    }
    return {
      success: true,
      userMessage: `Sent to ${truncate(config.url, 40)}`,
    };
  } catch (err) {
    return {
      success: false,
      error: err instanceof Error ? err.message : String(err),
    };
  }
}

function truncate(s: string, max: number): string {
  return s.length <= max ? s : `${s.slice(0, max - 1)}…`;
}
