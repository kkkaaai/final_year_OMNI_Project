# pebble-daemon

USB bridge that watches the OMNI pebble for button presses + recorded audio
and pushes everything to `omni-brain`. Designed to run on your Mac alongside
the pebble over USB-CDC while BLE is blocked on hardware.

## Flow

```
[pebble] --USB-CDC--> [pebble-daemon] --HTTPS--> [omni-brain] --WS--> [phone chat]
```

1. You press the button — daemon hits `/voice/begin`, server broadcasts
   `listening` to your phone
2. You release — pebble emits the recorded clip, daemon POSTs it to `/voice`
3. Server transcribes (Groq Whisper) → persists your message → runs Claude → broadcasts both bubbles

## Setup

```bash
pip install -e ./pebble-sdk           # (once) core SDK
pip install -e ./pebble-daemon
```

First time only:
```bash
pebble-daemon login --server-url http://127.0.0.1:8765
# prompts for your omni-brain email + password, caches JWT in
# ~/.omni/pebble-daemon.toml (0600)
```

To change server URL or account, run `login` again — the new values overwrite
the file.

## Run

Plug the pebble in, then:
```bash
pebble-daemon run
```

Leave it open. Press the pebble button to record; release to upload.
Ctrl-C to stop.

## What it does NOT do (yet)

- **No BLE.** Uses USB-CDC via `pebble-sdk`'s `UsbSerialTransport`. When
  the hardware's BLE brownout is fixed, swapping transports is a one-line
  change in `pebble_sdk.PebbleClient.auto()`.
- **No auto-start on boot.** Runs in your terminal. A `launchctl` plist
  comes later once the daemon has run in anger for a while.
- **No on-device STT.** All transcription happens server-side so tokens,
  costs, and prompts live in one place.
