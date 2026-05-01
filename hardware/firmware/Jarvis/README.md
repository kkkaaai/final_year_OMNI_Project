# Jarvis PCB — firmware tests

Bring-up sketches for the Jarvis board. Each numbered folder is a standalone
Arduino IDE sketch, ordered from simplest to full-feature. Promote a feature to
the next test only after the previous one is verified on hardware.

## Board settings (Arduino IDE)

- **Board:** ESP32S3 Dev Module
- **USB CDC On Boot:** Enabled
- **USB Mode:** Hardware CDC and JTAG
- **Flash Size:** 16MB
- **PSRAM:** OPI PSRAM
- **Upload Speed:** 921600

Pin map reference: `Jarvis_PCB_Pin_Map.md` at the repo root.

---

## `test_01_usb_mic/` — microphone over USB CDC

Goal: confirm the SPH0645 microphone captures usable audio.

1. Open `test_01_usb_mic/test_01_usb_mic.ino` in Arduino IDE, select the board
   settings above, and upload.
2. On the Mac, run the host-side listener:

   ```bash
   cd firmware/Jarvis/scripts
   python -m venv venv && source venv/bin/activate
   pip install -r requirements.txt

   # Needs OPENAI_API_KEY (env var or backend/.env). Use --no-transcribe to skip.
   python mic_check.py
   ```

3. Press and hold **SW4** on Jarvis to record, release to stop. The LED on IO39
   lights up while recording. Each recording is saved under
   `scripts/recordings/mic-YYYYMMDD-HHMMSS.wav` and the transcript is printed.

### Protocol (serial text + binary frames)

```
EVT BUTTON_DOWN\n
EVT AUDIO_START sr=16000 bits=16 ch=1 bytes=<N>\n
<N bytes of little-endian int16 PCM>
\n
EVT AUDIO_END\n
```

### Troubleshooting

- **Silent / very quiet WAV:** drop `SPH0645_SHIFT` in the sketch (try 10 or 9).
- **Clipping / distortion:** raise `SPH0645_SHIFT` (try 12 or 13).
- **No serial port found:** plug USB, check `ls /dev/tty.usbmodem*`, pass it via
  `--port`.
- **`ModuleNotFoundError: serial`:** activate the venv before running.

---

## Next tests (not yet implemented)

- `test_02_ble_mic/` — same mic capture streamed over BLE (mirrors `firmware/WearableMic/`).
- `test_03_speaker/` — MAX98357A playback smoke test.
- `test_04_battery/` — MAX17048 I2C fuel gauge readout.
- `test_05_motor/` — haptic motor pulse on IO7.
