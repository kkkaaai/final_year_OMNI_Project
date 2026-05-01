# pebble_bridge

Headless daemon that lets the OMNI pebble act as a voice input source for
OMNI Agent without any Mac-app changes.

## Flow

```
pebble (USB today, BLE later)
  └─ pebble-sdk (transport-agnostic event stream)
      └─ Whisper transcription
          └─ WebSocket → agent-control backend /ws/agent
              └─ orchestrator → executors (same path as the Mac app)
```

Every transcript lands in the backend with `input_source="pebble_hw_usb"`
so the orchestrator can tell where the command came from.

---

## Run it (daily use)

Three terminals (or three `tmux`/`screen` panes).

**Terminal 1 — backend** (Claude as the brain):

```bash
cd <repo>/agent-control/backend
MODEL_PROVIDER=anthropic ./venv/bin/uvicorn main:app --port 8000
```

Wait for `Uvicorn running on http://127.0.0.1:8000`.

**Terminal 2 — bridge daemon** (picks up the pebble and forwards to the backend):

```bash
<repo>/agent-control/daemons/pebble_bridge/run.sh
```

Wait for `[bridge] press SW4 on pebble to speak.`
First run auto-installs `pebble-sdk[transcribe]` into the backend venv —
that's expected, only happens once.

**Terminal 3 — you**: plug the pebble in, press and hold SW4, say the
command, release. Terminal 2 prints `[pebble] transcript: '…'` → step
updates → `[done] success=True`.

### Stop everything

```
Ctrl-C in each terminal
```

If a bridge ever gets orphaned and a new run can't open the serial port:

```bash
lsof /dev/cu.usbmodem*      # find the stuck process
kill -9 <PID>
```

---

## One-time setup (if you're on a fresh machine)

1. Back-end venv exists with deps installed:
   ```bash
   cd agent-control/backend
   python -m venv venv
   ./venv/bin/pip install -r requirements.txt
   ```
2. Keys in `.env` at the **repo root**
   (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY` required; `MISTRAL_API_KEY` /
   `HF_*` optional). `config.py` auto-discovers the root `.env`.
3. Firmware flashed with the `test_01_usb_mic.ino` sketch.

The `pebble-sdk` editable install is handled by `run.sh` on first launch.

---

## Config (env vars)

| Var | Default | Purpose |
|---|---|---|
| `PEBBLE_BRIDGE_BACKEND_WS` | `ws://localhost:8000/ws/agent` | Backend WebSocket URL |
| `PEBBLE_BRIDGE_SERIAL_PORT` | autodetect | Pin a specific `/dev/tty.usbmodem*` |
| `PEBBLE_BRIDGE_AUTH_TOKEN` | *(unset)* | Bearer token forwarded as `auth_token` in `start_task` |
| `PEBBLE_BRIDGE_INPUT_SOURCE` | `pebble_hw_usb` | Tag sent to backend (switch to `pebble_hw_ble` when BLE lands) |
| `PEBBLE_BRIDGE_ACTIVE_APP` | `Finder` | `active_app` sent to backend context |
| `MODEL_PROVIDER` (backend) | `mistral` per `.env` | Set to `anthropic` to route through Claude |
| `ANTHROPIC_MODEL` (backend) | `claude-sonnet-4-6` | Bump to `claude-opus-4-7` for harder planning |
| `OPENAI_API_KEY` | — | Required — the bridge calls Whisper |

---

## Troubleshooting

- **Backend log says `Model call failed: All connection attempts failed`** —
  almost always a missing/wrong API key or the wrong `MODEL_PROVIDER`.
  Confirm the key in the root `.env` and the launch env.
- **Whisper misheard** ("open software" instead of "open Safari") —
  bridge auto-cancels the orchestrator task. Just press SW4 and say it
  again, more clearly.
- **Port conflict** (`device reports readiness ... multiple access on port`) —
  a previous bridge is still holding the serial port. See "Stop everything"
  above.
- **Bridge prints nothing after button press** — stdout buffering. `run.sh`
  launches with unbuffered stdout; if you're running `bridge.py` directly,
  use `python -u bridge.py`.

---

## BLE-readiness

When the battery unblocks BLE, fill in
`pebble-sdk/pebble_sdk/transport/ble.py` and set
`PEBBLE_BRIDGE_INPUT_SOURCE=pebble_hw_ble`. No other change to this
daemon is needed.
