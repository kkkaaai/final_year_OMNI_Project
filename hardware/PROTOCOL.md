# Pebble ↔ Host Wire Protocol (v1)

This document is the contract between the OMNI pebble firmware and any host
client (Python, Swift, Node, …). It is **transport-agnostic** — the same event
stream is emitted over USB-CDC today and over BLE once the battery lands. The
`pebble-sdk/` Python package is the reference implementation.

`PROTOCOL_VERSION = 1`

---

## 1. Event types

The pebble emits a small, typed event stream. Every event has a canonical
text form prefixed with `EVT `. Audio events are followed by a raw binary
payload and terminated by an `EVT AUDIO_END` marker.

| Event | Text form | Payload | Meaning |
|---|---|---|---|
| HELLO | `EVT HELLO version=<int> device=<name> fw=<semver>` | — | Sent once at boot. Clients verify `version <= PROTOCOL_VERSION` they support. |
| READY | `READY sr=<int> max_s=<int>` | — | Boot banner; informational, not strictly required. |
| BUTTON_DOWN | `EVT BUTTON_DOWN` | — | User pressed the record button. |
| BUTTON_UP | `EVT BUTTON_UP` | — | User released the record button. *(Optional; current firmware folds this into AUDIO_START.)* |
| AUDIO_START | `EVT AUDIO_START sr=<int> bits=<int> ch=<int> bytes=<int>` | `<bytes>` raw PCM, little-endian, interleaved | Header announcing an audio clip. Header key order is not significant; clients must parse `key=value` tokens. |
| AUDIO_END | `EVT AUDIO_END` | — | Marks the end of the payload. Clients must wait for this before processing the next event. |
| MAX_DURATION | `EVT MAX_DURATION` | — | Recording hit the firmware-side cap (currently 10 s) and was auto-stopped. |
| ERR | `ERR <message>` | — | Firmware-side error; clients log and continue. |

Any line not prefixed with `EVT ` / `ERR ` / `READY ` is free-form diagnostic
output and should be logged verbatim without parsing.

---

## 2. Audio spec

- Sample rate: **16000 Hz**
- Bit depth: **16-bit signed**
- Channels: **1 (mono)**
- Byte order: **little-endian**
- Format: raw PCM (no WAV header; host wraps as needed)

Clients must honor the `sr/bits/ch` values in the `AUDIO_START` line, not
hardcode them. This lets us change sampling without breaking clients.

---

## 3. USB-CDC framing

Transport: USB Communications Device Class serial, 115200 baud.

Framing rules:
1. Events are **line-terminated** with `\n` (firmware emits `\r\n`, clients
   should strip both).
2. The binary PCM payload immediately follows the `AUDIO_START` line — it is
   **not** newline-escaped. The host reads exactly `bytes=<N>` bytes before
   looking for the next line.
3. After the payload, the firmware writes one blank line (so a terminal
   doesn't render the next marker glued to the binary) followed by
   `EVT AUDIO_END`.

Reference firmware: `hardware/firmware/Jarvis/test_01_usb_mic/test_01_usb_mic.ino`
(see `stopRecording()` for the exact emission order).

### Port discovery

On macOS, the Jarvis board typically enumerates as `/dev/tty.usbmodem*`. The
SDK autodetects via `pyserial.tools.list_ports` looking for `usbmodem` or
`usbserial` in the device path. Callers can override with an explicit port.

---

## 4. BLE framing (stub — awaiting battery)

BLE transport is defined here for future implementation. The USB-CDC event
semantics are identical; only the framing changes.

- Device name: `JarvisMic`
- Service UUID: `4fafc201-1fb5-459e-8fcc-c5c9c331914b`
- Audio notify characteristic: `beb5483e-36e1-4688-b7f5-ea07361b26a8`
- Command write characteristic: `8d8218b6-97bc-4527-a8db-13094ac06b1d`

Framing:
1. Event text lines are sent as UTF-8 notifications on the audio characteristic
   (typically ≤20 bytes per notify so they fit in one MTU without fragmenting).
2. During a recording, PCM chunks of **480 bytes** are notified back-to-back
   between `RECORDING_START` / `RECORDING_END` markers, paced at ~30 ms.
3. Host deduces chunk boundaries from marker events, not from chunk length.

Reference firmware: `hardware/firmware/Jarvis/test_02_ble_mic/` (disabled
pending power-delivery fix — see `hardware/README.md`).

> **Status**: `pebble_sdk.transport.ble.BleTransport` currently raises
> `NotImplementedError`. It will be filled in once the battery unblocks BLE
> bring-up. No consumer code needs to change when it does — the event API is
> the same.

---

## 5. Versioning

- The firmware advertises `version=<int>` in the `HELLO` line. v1 is the
  current contract.
- Breaking changes bump `PROTOCOL_VERSION`. Clients should reject streams
  whose `HELLO` advertises a version they don't understand, with a clear
  error pointing at this document.
- Additive events (new `EVT` types, new header fields) do **not** bump the
  version. Clients must ignore unknown events and unknown `key=value` tokens.

---

## 6. Reference implementations

- USB-CDC parser: `pebble-sdk/pebble_sdk/transport/usb_serial.py`
- High-level client: `pebble-sdk/pebble_sdk/client.py`
- Examples: `pebble-sdk/examples/hello_pebble.py`,
  `pebble-sdk/examples/transcribe_loop.py`
- End-to-end integration with OMNI Agent:
  `agent-control/daemons/pebble_bridge/bridge.py`
