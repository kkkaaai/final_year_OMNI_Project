import { TranscriptEvent, HandleResult } from '../../shared/transcript';
import { ensureGoogleAccessToken } from '../../core/auth/googleOAuth';

const EVENTS_ENDPOINT =
  'https://www.googleapis.com/calendar/v3/calendars/primary/events';

const DEFAULT_LEAD_MINUTES = 5;
const DEFAULT_DURATION_MINUTES = 60;

export async function createEventFromTranscript(
  event: TranscriptEvent
): Promise<HandleResult> {
  let token: string;
  try {
    token = await ensureGoogleAccessToken();
  } catch (err) {
    return {
      success: false,
      error: err instanceof Error ? err.message : String(err),
    };
  }

  const start = new Date(Date.now() + DEFAULT_LEAD_MINUTES * 60_000);
  const end = new Date(start.getTime() + DEFAULT_DURATION_MINUTES * 60_000);
  const timeZone = getLocalTimeZone();

  const body = {
    summary: firstSentence(event.transcript) || 'Pebble note',
    description: event.transcript,
    start: { dateTime: start.toISOString(), timeZone },
    end: { dateTime: end.toISOString(), timeZone },
  };

  const response = await fetch(EVENTS_ENDPOINT, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    const msg = await response.text().catch(() => '');
    return {
      success: false,
      error: `Calendar ${response.status}: ${msg.slice(0, 200)}`,
    };
  }

  return {
    success: true,
    userMessage: `Event added at ${formatTime(start)}`,
  };
}

function firstSentence(text: string): string {
  const match = text.trim().match(/^(.+?[.!?])(?:\s|$)/);
  const candidate = match ? match[1] : text.trim();
  return candidate.length > 80 ? `${candidate.slice(0, 77)}…` : candidate;
}

function getLocalTimeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone ?? 'UTC';
  } catch {
    return 'UTC';
  }
}

function formatTime(d: Date): string {
  try {
    return d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
  } catch {
    return d.toISOString().slice(11, 16);
  }
}
