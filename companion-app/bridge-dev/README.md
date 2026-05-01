# bridge-dev — Mac ↔ phone WebSocket bridge

A ~200-line shim that lets you develop the companion app on your phone
against a USB-connected pebble, so you can iterate without waiting for BLE
hardware bring-up.

```
   ┌────────┐   USB-CDC    ┌──────────────┐   WebSocket    ┌────────────┐
   │ pebble │ ───────────► │ ws_bridge.py │ ─────────────► │ phone app  │
   │        │              │  (your Mac)  │                │ WSTransport │
   └────────┘              └──────────────┘                └────────────┘
```

The bridge re-uses the existing `pebble-sdk` `PebbleClient` — no wire-protocol
code lives here.

## Install

```bash
cd companion-app/bridge-dev
python -m venv .venv && source .venv/bin/activate
pip install -e .
```

The `pebble-sdk` dependency is pinned to `../../pebble-sdk` (editable), so any
edits to the SDK are picked up immediately.

## Run

```bash
# Usual case: autodetect pebble USB port, listen on all interfaces on 8765
ws_bridge_py=$(python -c 'import ws_bridge, os; print(os.path.abspath(ws_bridge.__file__))')
python "$ws_bridge_py"

# Or with options
python ws_bridge.py --host 0.0.0.0 --port 8765 --pebble-port /dev/tty.usbmodem1234
```

Then on the phone, open the companion app → **Settings → Transport**:

1. Set mode to **WebSocket (dev)**.
2. Set URL to `ws://<your-mac-lan-ip>:8765` (e.g. `ws://192.168.1.42:8765`).
3. Tap **Apply**.

Press the physical pebble button and speak — the transcript appears in the app.

## Protocol

Mac → app (JSON over WS):

```jsonc
{"type": "hello",        "version": 1, "device": "Jarvis", "fw": "1.0.0"}
{"type": "button_down"}
{"type": "button_up"}
{"type": "audio_clip",
 "clip": {"pcmB64": "<base64 PCM>", "sampleRate": 16000, "bits": 16, "channels": 1},
 "pressDurationMs": 2400}
{"type": "max_duration"}
{"type": "error",        "message": "..."}
```

App → Mac (JSON over WS):

```jsonc
{"type": "haptic", "pattern": "short" | "long" | "triple"}
{"type": "led",    "color": "#A86B6B", "pattern": "pulse" | "solid" | "off"}
```

Commands are currently logged but not forwarded to the pebble; the pebble-sdk
doesn't yet expose a `send_command` path. Wire up when it does.

## Troubleshooting

- **"Device not found" in the bridge log** — the pebble isn't on USB, or it's
  on a port the SDK doesn't recognise. Pass `--pebble-port /dev/tty.usbmodem*`.
- **Phone can't connect to `ws://<ip>:8765`** — make sure the Mac firewall
  allows inbound on the port; or test locally with `ws://localhost:8765` using
  an iOS simulator / web build.
- **BLE** — will replace this bridge entirely once the battery-driven pebble
  advertises. Same event shapes; the app's `BleTransport` plugs in.
