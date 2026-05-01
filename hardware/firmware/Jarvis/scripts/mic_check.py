#!/usr/bin/env python3
"""
mic_check.py — thin wrapper over pebble-sdk.

Listens on the pebble's USB CDC port, writes each recording to a WAV file,
and (optionally) transcribes it via OpenAI Whisper. All wire-protocol parsing
lives in `pebble-sdk/`; this script just wires up the callbacks.

Usage:
    python mic_check.py                    # auto-detect port
    python mic_check.py --port /dev/tty.usbmodem101
    python mic_check.py --no-transcribe    # save WAV only, skip Whisper

SDK install:
    pip install -e ../../../../pebble-sdk
    # or from repo root:
    pip install -e ./pebble-sdk
"""

import argparse
import sys
import time
import wave
from pathlib import Path

from pebble_sdk import PebbleClient
from pebble_sdk.transcribe import resolve_openai_key, whisper_transcribe
from pebble_sdk.transport.usb_serial import UsbSerialTransport

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT  = SCRIPT_DIR.parents[3]
RECORDINGS = SCRIPT_DIR / "recordings"


def save_wav(path: Path, pcm: bytes, sr: int, bits: int, ch: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(bits // 8)
        w.setframerate(sr)
        w.writeframes(pcm)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default=None, help="Serial port (default: auto-detect)")
    ap.add_argument("--out", default=str(RECORDINGS), help="WAV output directory")
    ap.add_argument("--no-transcribe", action="store_true", help="Skip Whisper call")
    args = ap.parse_args()

    api_key = None
    if not args.no_transcribe:
        api_key = resolve_openai_key(extra_env_paths=[
            REPO_ROOT / ".env",
            REPO_ROOT / "agent-control" / "backend" / ".env",
        ])
        if not api_key:
            print("OPENAI_API_KEY not found (env or backend/.env). "
                  "Run with --no-transcribe to skip.")
            return 1

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    def handle_clip(clip):
        if not clip.pcm:
            print("(empty recording)\n")
            return

        ts = time.strftime("%Y%m%d-%H%M%S")
        wav_path = out_dir / f"mic-{ts}.wav"
        save_wav(wav_path, clip.pcm, clip.sr, clip.bits, clip.ch)
        print(f"Saved {wav_path} ({clip.duration_s:.1f}s)")

        if args.no_transcribe:
            print()
            return

        try:
            text = whisper_transcribe(clip.pcm, sr=clip.sr, bits=clip.bits,
                                       ch=clip.ch, api_key=api_key)
            print(f"\n  TRANSCRIPT: {text or '(empty)'}\n")
        except Exception as e:
            print(f"  Whisper error: {e}\n")

    client = PebbleClient(UsbSerialTransport(port=args.port))
    client.on_hello(lambda h: print(f"[pebble] v{h.version} device={h.device} fw={h.fw}"))
    client.on_audio_clip(handle_clip)

    print("Ready. Press and hold SW4 on Jarvis to record.\n")
    try:
        client.run()
    except KeyboardInterrupt:
        print("\nExiting.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
