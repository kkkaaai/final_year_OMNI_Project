# OMNI Hardware — the agent pebble

A walkie-talkie for AI agents. You pick it up, press the button, speak your
command; an agent somewhere (your Mac, the cloud, a custom backend) does the
work; the pebble confirms with haptic patterns. A companion app holds the
history and the detail surface.

The hardware is a **communication layer** — it doesn't care which agent you
talk to. It speaks a shared protocol (initially BLE + MCP); you plug in the
agent of your choice. Think of it as the channel knob on an old walkie, not
a smart speaker locked to one ecosystem.

## Design principles

- **One button.** Hold to talk. Double-press to cancel. Nothing else.
- **Haptic, not audio.** No speaker in v1 — buzz patterns communicate state.
- **Private by default.** Listens only while the button is held.
- **Brain-agnostic.** The pebble is I/O; plug it into Claude, OMNI, or your own.
- **Pebble-sized.** <30 g, fits closed fist, single LED ring, nothing else.

## Haptic vocabulary (v1 draft)

| Pattern | Meaning |
|---|---|
| Continuous light buzz | Listening (while button held) |
| Single short pulse | Heard you — working on it |
| Double pulse | Done ✓ |
| Long single pulse | Something went wrong — check the app |
| Triple rapid pulse | Needs your input — check the phone |
| Sharp triple (distinct) | Task cancelled |

Five patterns max. Adding a sixth means killing one first.

## Folder layout

```
hardware/
├── docs/
│   └── Jarvis_PCB_Pin_Map.md      — ESP32-S3 + SPH0645 + MAX98357A + MAX17048 pin map
└── firmware/
    ├── WearableMic/                — legacy mic-only BLE sketch (INMP441, kept for reference)
    └── Jarvis/                     — active test sketches for the Jarvis PCB
        ├── test_00_i2s_probe/      — raw I2S diagnostic (no button, no buffering)
        ├── test_01_usb_mic/        — push-to-talk capture over USB CDC, WAV → Whisper
        ├── test_02_ble_mic/        — same capture over BLE (needs stiffer power than a laptop USB port)
        └── scripts/
            ├── mic_check.py        — host listener for the USB test
            ├── ble_mic_check.py    — host listener for the BLE test
            └── requirements.txt
```

## Bring-up order

Each test is a step closer to the real pebble — validate one before moving on.

1. `test_00_i2s_probe` — raw I2S readout. Confirms the mic is alive and reveals
   the SPH0645's massive DC bias (~−260M counts). If min/max don't swing when
   you tap the mic, you have a wiring issue, not a firmware issue.
2. `test_01_usb_mic` — full capture path over USB CDC. Fastest feedback loop
   for iterating on DSP (DC removal, gain) and transcript quality.
3. `test_02_ble_mic` — same pipeline over BLE. **Needs proper power delivery**
   (battery or wall adapter + short thick cable). Laptop USB ports typically
   brown out when the BLE radio turns on.

## Firmware quirks worth knowing

- **SPH0645 DC bias:** the chip emits a fixed offset around −260 million counts
  on the 32-bit I2S frame. Subtract the per-buffer mean before right-shifting
  or every sample saturates to −32768.
- **Gain:** shift by 9 (`>>9`) after DC removal gives ~50% full-scale on
  normal speech. Tune down to 8 for quiet voices, up to 10 for loud.
- **Brownout during BLE init:** if the board reboots in a loop showing
  `E BOD: Brownout detector was triggered`, that's a power-supply issue.
  The BLE radio turn-on current spike exceeds what marginal USB ports
  deliver. Not a firmware bug.

## Next steps (not yet built)

- `test_03_speaker/` — MAX98357A playback smoke test (will probably be skipped;
  v1 pebble has no speaker)
- `test_04_battery/` — MAX17048 fuel gauge readout over I²C
- `test_05_motor/` — haptic motor PWM patterns on IO7
- Integration with `agent-control/` executors as the first "brain" the pebble
  can talk to

## Related

- `agent-control/` — the current default agent the pebble connects to
- `memory/` — a second brain the pebble can switch channel to
