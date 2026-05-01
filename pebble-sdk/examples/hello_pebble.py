#!/usr/bin/env python3
"""Minimal pebble-sdk smoke test. Plug in the pebble, run, press SW4, watch events.

Usage:
    python examples/hello_pebble.py                 # autodetect port
    python examples/hello_pebble.py --port /dev/tty.usbmodem101
"""

import argparse
import logging

from pebble_sdk import PebbleClient
from pebble_sdk.transport.usb_serial import UsbSerialTransport


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default=None, help="Serial port (default: auto)")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    client = PebbleClient(UsbSerialTransport(port=args.port))
    client.on_hello(lambda h: print(f"[hello] v{h.version} device={h.device} fw={h.fw}"))
    client.on_button_down(lambda: print("[button] down"))
    client.on_button_up(lambda: print("[button] up"))
    client.on_max_duration(lambda: print("[audio] max duration hit"))
    client.on_audio_clip(lambda clip: print(
        f"[audio] {len(clip.pcm)} bytes, {clip.duration_s:.2f}s, "
        f"sr={clip.sr} bits={clip.bits} ch={clip.ch}"
    ))

    print("Ready. Ctrl-C to exit.")
    try:
        client.run()
    except KeyboardInterrupt:
        print("\nExiting.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
