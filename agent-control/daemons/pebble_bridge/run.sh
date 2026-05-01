#!/usr/bin/env bash
# Launch the pebble_bridge daemon using the agent-control backend venv.
#
# Plug pebble into USB, run this script, press SW4 on the pebble to speak.
# The backend (uvicorn main:app --port 8000) must already be running.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT_CONTROL_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
REPO_ROOT="$(cd "$AGENT_CONTROL_DIR/.." && pwd)"

VENV_PY="$AGENT_CONTROL_DIR/backend/venv/bin/python"
if [[ ! -x "$VENV_PY" ]]; then
    echo "Backend venv missing: $VENV_PY"
    echo "Create it first: cd agent-control/backend && python -m venv venv && pip install -r requirements.txt"
    exit 1
fi

# Ensure pebble-sdk is importable (editable install, idempotent).
if ! "$VENV_PY" -c "import pebble_sdk" 2>/dev/null; then
    echo "[bridge] installing pebble-sdk[transcribe] into backend venv..."
    "$VENV_PY" -m pip install -e "$REPO_ROOT/pebble-sdk[transcribe]" >/dev/null
fi

exec "$VENV_PY" "$SCRIPT_DIR/bridge.py" "$@"
