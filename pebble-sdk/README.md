# pebble-sdk

Plug-and-play Python client for the OMNI pebble hardware.

The SDK abstracts how bytes arrive — USB-CDC today, BLE once the battery
unblocks BLE bring-up — behind a single callback-based API. Any app that
wants to consume the pebble (OMNI Agent, a custom tool, a Jupyter notebook)
should depend on this package instead of re-parsing the wire protocol.

Wire protocol: [../hardware/PROTOCOL.md](../hardware/PROTOCOL.md).

## Install

```bash
pip install -e ./pebble-sdk                   # core: USB only
pip install -e "./pebble-sdk[transcribe]"     # + optional OpenAI Whisper helper
pip install -e "./pebble-sdk[ble]"            # + optional BLE transport deps
```

## Quickstart

```python
from pebble_sdk import PebbleClient

client = PebbleClient.auto()              # picks USB today; BLE later
client.on_hello(lambda h: print("pebble ready:", h))
client.on_button_down(lambda: print("recording..."))
client.on_audio_clip(lambda clip: print(f"got {len(clip.pcm)} bytes @ {clip.sr} Hz"))
client.run()                              # blocking; Ctrl-C to stop
```

With transcription:

```python
from pebble_sdk import PebbleClient
from pebble_sdk.transcribe import whisper_transcribe

def handle_clip(clip):
    text = whisper_transcribe(clip.pcm, sr=clip.sr)
    print("TRANSCRIPT:", text)

client = PebbleClient.auto()
client.on_audio_clip(handle_clip)
client.run()
```

## Transports

- `UsbSerialTransport` — real implementation (autodetects `/dev/tty.usbmodem*`,
  override with `port=`).
- `BleTransport` — documented stub; raises `NotImplementedError` with a
  pointer to PROTOCOL.md §BLE until the battery lands. Consumer code does
  not change when it ships.

`PebbleClient.auto()` currently returns USB. Override with
`PebbleClient(transport=MyTransport(...))` if you need to pin a specific
transport or port.
