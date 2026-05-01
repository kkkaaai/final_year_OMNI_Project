/**
 * S2 bootstrap is intentionally empty — the chat socket is managed by
 * `chatStore` on demand, not a long-lived global service.
 *
 * S4 will bring back a PebbleService here (transport → forward audio frames
 * to the server over the chat socket; no on-device STT).
 */
export function bootstrap(): void {
  // no-op
}
