"""Runtime config for the pebble_bridge daemon.

Env vars override defaults. Intentionally tiny — this daemon is meant to be
dumb plumbing, not a config surface.
"""

import os

BACKEND_WS_URL = os.environ.get(
    "PEBBLE_BRIDGE_BACKEND_WS",
    "ws://localhost:8000/ws/agent",
)

# Mirror of `agent-control/backend/core/input_sources.PEBBLE_HW_USB`. Kept as
# a literal so the daemon can run without importing backend code (it talks to
# the backend over the wire), but if PEBBLE_HW_USB is ever renamed, update
# this default in lockstep — the backend will silently drop unknown values
# via input_sources.normalize() and this daemon's transcripts would stop
# being tagged.
INPUT_SOURCE_TAG = os.environ.get("PEBBLE_BRIDGE_INPUT_SOURCE", "pebble_hw_usb")

# Override to pin a specific serial port; leave unset for autodetect.
PEBBLE_SERIAL_PORT = os.environ.get("PEBBLE_BRIDGE_SERIAL_PORT") or None

# Optional Bearer token forwarded as auth_token in start_task. Leave unset in dev.
AUTH_TOKEN = os.environ.get("PEBBLE_BRIDGE_AUTH_TOKEN") or None

# The active_app value the backend sees. The pebble has no notion of the
# frontmost Mac app; "Finder" is a safe default that doesn't trigger browser
# snapshot enrichment.
DEFAULT_ACTIVE_APP = os.environ.get("PEBBLE_BRIDGE_ACTIVE_APP", "Finder")
