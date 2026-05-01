import { TranscriptEvent, HandleResult } from '../../shared/transcript';
import { ensureGoogleAccessToken } from '../../core/auth/googleOAuth';

const DRAFTS_ENDPOINT = 'https://gmail.googleapis.com/gmail/v1/users/me/drafts';

export async function draftFromTranscript(event: TranscriptEvent): Promise<HandleResult> {
  let token: string;
  try {
    token = await ensureGoogleAccessToken();
  } catch (err) {
    return {
      success: false,
      error: err instanceof Error ? err.message : String(err),
    };
  }

  const raw = encodeRfc2822Message({
    subject: firstSentence(event.transcript) || 'Pebble voice note',
    body: event.transcript,
  });

  const response = await fetch(DRAFTS_ENDPOINT, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ message: { raw } }),
  });

  if (!response.ok) {
    const body = await response.text().catch(() => '');
    return {
      success: false,
      error: `Gmail ${response.status}: ${body.slice(0, 200)}`,
    };
  }

  return {
    success: true,
    userMessage: 'Draft created in Gmail',
  };
}

function encodeRfc2822Message(msg: { subject: string; body: string }): string {
  const lines = [
    `Subject: ${sanitizeHeader(msg.subject)}`,
    'Content-Type: text/plain; charset=UTF-8',
    'MIME-Version: 1.0',
    '',
    msg.body,
  ].join('\r\n');
  return base64UrlEncode(lines);
}

function sanitizeHeader(s: string): string {
  return s.replace(/[\r\n]+/g, ' ').trim().slice(0, 180);
}

function firstSentence(text: string): string {
  const match = text.trim().match(/^(.+?[.!?])(?:\s|$)/);
  const candidate = match ? match[1] : text.trim();
  return candidate.length > 80 ? `${candidate.slice(0, 77)}…` : candidate;
}

function base64UrlEncode(text: string): string {
  // Use btoa when available (web); fall back to a pure-JS encoder.
  const utf8 = utf8Encode(text);
  const b64 = typeof btoa === 'function' ? btoa(binaryString(utf8)) : pureBase64(utf8);
  return b64.replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function utf8Encode(text: string): Uint8Array {
  if (typeof TextEncoder !== 'undefined') return new TextEncoder().encode(text);
  const out: number[] = [];
  for (let i = 0; i < text.length; i += 1) {
    const c = text.charCodeAt(i);
    if (c < 0x80) out.push(c);
    else if (c < 0x800) out.push(0xc0 | (c >> 6), 0x80 | (c & 0x3f));
    else out.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 0x3f), 0x80 | (c & 0x3f));
  }
  return new Uint8Array(out);
}

function binaryString(bytes: Uint8Array): string {
  let s = '';
  for (let i = 0; i < bytes.length; i += 1) s += String.fromCharCode(bytes[i]);
  return s;
}

const ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
function pureBase64(bytes: Uint8Array): string {
  let out = '';
  let i = 0;
  for (; i + 2 < bytes.length; i += 3) {
    const n = (bytes[i] << 16) | (bytes[i + 1] << 8) | bytes[i + 2];
    out += ALPHABET[(n >> 18) & 63];
    out += ALPHABET[(n >> 12) & 63];
    out += ALPHABET[(n >> 6) & 63];
    out += ALPHABET[n & 63];
  }
  if (i < bytes.length) {
    const rem = bytes.length - i;
    const n = (bytes[i] << 16) | (rem === 2 ? bytes[i + 1] << 8 : 0);
    out += ALPHABET[(n >> 18) & 63];
    out += ALPHABET[(n >> 12) & 63];
    out += rem === 2 ? ALPHABET[(n >> 6) & 63] : '=';
    out += '=';
  }
  return out;
}
