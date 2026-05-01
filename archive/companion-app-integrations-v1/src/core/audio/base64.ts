/**
 * Pure-JS base64 encoders for Uint8Array. RN doesn't ship Buffer by default,
 * and atob/btoa operate on strings, so we handle the byte round-trip here.
 */

const CHARS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';

export function base64Decode(b64: string): Uint8Array {
  const clean = b64.replace(/[^A-Za-z0-9+/=]/g, '');
  const padded = clean.padEnd(Math.ceil(clean.length / 4) * 4, '=');
  const lookup = new Uint8Array(123);
  for (let i = 0; i < CHARS.length; i += 1) lookup[CHARS.charCodeAt(i)] = i;

  const outLen = (padded.length / 4) * 3 - countEquals(padded);
  const out = new Uint8Array(outLen);
  let o = 0;
  for (let i = 0; i < padded.length; i += 4) {
    const a = lookup[padded.charCodeAt(i)];
    const b = lookup[padded.charCodeAt(i + 1)];
    const c = padded.charCodeAt(i + 2) === 61 ? 0 : lookup[padded.charCodeAt(i + 2)];
    const d = padded.charCodeAt(i + 3) === 61 ? 0 : lookup[padded.charCodeAt(i + 3)];
    if (o < outLen) out[o++] = (a << 2) | (b >> 4);
    if (o < outLen) out[o++] = ((b & 0x0f) << 4) | (c >> 2);
    if (o < outLen) out[o++] = ((c & 0x03) << 6) | d;
  }
  return out;
}

function countEquals(s: string): number {
  let n = 0;
  for (let i = s.length - 1; i >= 0 && s[i] === '='; i -= 1) n += 1;
  return n;
}
