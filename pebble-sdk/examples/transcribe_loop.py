#!/usr/bin/env python3
"""Button → audio → Whisper → stdout.

Usage:
    OPENAI_API_KEY=... python examples/transcribe_loop.py
    python examples/transcribe_loop.py --port /dev/tty.usbmodem101
"""

import argparse
import logging

from pebble_sdk import PebbleClient
from pebble_sdk.transcribe import resolve_openai_key, whisper_transcribe
from pebble_sdk.transport.usb_serial import UsbSerialTransport


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default=None, help="Serial port (default: auto)")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    api_key = resolve_openai_key()
    if not api_key:
        print("OPENAI_API_KEY not found (env or common .env paths).")
        return 1

    client = PebbleClient(UsbSerialTransport(port=args.port))
    client.on_button_down(lambda: print("recording..."))

    def handle_clip(clip):
        if not clip.pcm:
            print("(empty recording)\n")
            return
        print(f"transcribing {clip.duration_s:.1f}s...")
        try:
            text = whisper_transcribe(clip.pcm, sr=clip.sr, bits=clip.bits,
                                       ch=clip.ch, api_key=api_key)
            print(f"\n  TRANSCRIPT: {text or '(empty)'}\n")
        except Exception as e:
            print(f"  Whisper error: {e}\n")

    client.on_audio_clip(handle_clip)

    print("Ready. Press SW4 to record. Ctrl-C to exit.")
    try:
        client.run()
    except KeyboardInterrupt:
        print("\nExiting.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
