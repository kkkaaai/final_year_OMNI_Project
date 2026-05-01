#!/usr/bin/env python3
"""
ble_mic_check.py — BLE counterpart of mic_check.py.

Scans for the Jarvis BLE peripheral (service UUID matches
firmware/Jarvis/test_02_ble_mic/config.h), subscribes to the audio TX
characteristic, accumulates PCM between RECORDING_START / RECORDING_END
markers, writes a WAV, and prints a Whisper transcript.

Usage:
    python ble_mic_check.py
    python ble_mic_check.py --no-transcribe
"""

import argparse
import asyncio
import os
import re
import sys
import time
import wave
from pathlib import Path

from bleak import BleakClient, BleakScanner

SERVICE_UUID    = "4fafc201-1fb5-459e-8fcc-c5c9c331914b"
CHAR_AUDIO_TX   = "beb5483e-36e1-4688-b7f5-ea07361b26a8"
CHAR_COMMAND_RX = "8d8218b6-97bc-4527-a8db-13094ac06b1d"

MARKER_BUTTON_DOWN = "BUTTON_DOWN"
MARKER_START       = "RECORDING_START"
MARKER_END         = "RECORDING_END"
KNOWN_MARKERS      = {MARKER_BUTTON_DOWN, MARKER_START, MARKER_END}

SAMPLE_RATE = 16000
BITS        = 16
CHANNELS    = 1

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT  = SCRIPT_DIR.parents[3]   # .../<repo>/hardware/firmware/Jarvis/scripts -> <repo>
RECORDINGS = SCRIPT_DIR / "recordings"


def load_openai_key():
    key = os.environ.get("OPENAI_API_KEY")
    if key:
        return key
    for candidate in (REPO_ROOT / ".env", REPO_ROOT / "agent-control" / "backend" / ".env"):
        if candidate.exists():
            for line in candidate.read_text().splitlines():
                m = re.match(r'\s*OPENAI_API_KEY\s*=\s*"?([^"\s]+)"?', line)
                if m:
                    return m.group(1)
    return None


def try_decode_marker(data: bytes):
    if not (0 < len(data) <= 20):
        return None
    try:
        text = data.decode("utf-8").strip()
    except UnicodeDecodeError:
        return None
    return text if text in KNOWN_MARKERS else None


def save_wav(path: Path, pcm: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(CHANNELS)
        w.setsampwidth(BITS // 8)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm)


def transcribe(path: Path, api_key: str) -> str:
    from openai import OpenAI
    client = OpenAI(api_key=api_key)
    with open(path, "rb") as f:
        rsp = client.audio.transcriptions.create(
            model="whisper-1",
            file=f,
            response_format="text",
        )
    return str(rsp).strip()


class Session:
    def __init__(self, out_dir: Path, api_key):
        self.out_dir = out_dir
        self.api_key = api_key
        self.buffer = bytearray()
        self.receiving = False

    def on_notify(self, _sender, data: bytearray):
        raw = bytes(data)
        marker = try_decode_marker(raw)
        if marker == MARKER_BUTTON_DOWN:
            print("[dev] BUTTON_DOWN")
        elif marker == MARKER_START:
            print("[dev] RECORDING_START")
            self.buffer = bytearray()
            self.receiving = True
        elif marker == MARKER_END:
            self.receiving = False
            self._finish()
        elif self.receiving:
            self.buffer.extend(raw)

    def _finish(self):
        n = len(self.buffer)
        if n == 0:
            print("(empty recording)")
            return
        secs = n / (SAMPLE_RATE * (BITS // 8) * CHANNELS)
        print(f"[dev] RECORDING_END  {n} bytes (~{secs:.1f}s)")

        ts = time.strftime("%Y%m%d-%H%M%S")
        wav_path = self.out_dir / f"ble-{ts}.wav"
        save_wav(wav_path, bytes(self.buffer))
        print(f"Saved {wav_path}")

        if self.api_key is None:
            print()
            return
        try:
            text = transcribe(wav_path, self.api_key)
            print(f"\n  TRANSCRIPT: {text or '(empty)'}\n")
        except Exception as e:
            print(f"  Whisper error: {e}\n")


async def find_device(timeout=15.0):
    print(f"Scanning for JarvisMic (service {SERVICE_UUID[:8]}...) ...")
    def match(device, adv):
        if adv.service_uuids and SERVICE_UUID.lower() in [u.lower() for u in adv.service_uuids]:
            return True
        if device.name and "Jarvis" in device.name:
            return True
        return False
    device = await BleakScanner.find_device_by_filter(match, timeout=timeout)
    return device


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-transcribe", action="store_true")
    ap.add_argument("--out", default=str(RECORDINGS))
    args = ap.parse_args()

    api_key = None
    if not args.no_transcribe:
        api_key = load_openai_key()
        if not api_key:
            print("OPENAI_API_KEY not found. Use --no-transcribe to skip.")
            return 1

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    device = await find_device()
    if not device:
        print("No Jarvis BLE device found. Is it powered, advertising, and in range?")
        return 1

    print(f"Connecting to {device.name or 'JarvisMic'} ({device.address})")

    session = Session(out_dir, api_key)

    async with BleakClient(device) as client:
        print(f"Connected. MTU={client.mtu_size}")
        await client.start_notify(CHAR_AUDIO_TX, session.on_notify)
        print("Subscribed to audio TX. Press SW4 on Jarvis to record.\n")

        try:
            while True:
                await asyncio.sleep(1.0)
                if not client.is_connected:
                    print("BLE disconnected, exiting.")
                    break
        except KeyboardInterrupt:
            print("\nExiting.")
        finally:
            try:
                await client.stop_notify(CHAR_AUDIO_TX)
            except Exception:
                pass

    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
