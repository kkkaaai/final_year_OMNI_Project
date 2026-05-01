#!/bin/bash
# ==============================================================================
# OMNI IoT Setup Script — Zigbee Smart Light Control
# ==============================================================================
# Sets up the full Zigbee/MQTT stack for OMNI voice-controlled smart lights.
#
# Hardware required:
#   - SONOFF ZBDongle-E (Zigbee 3.0 USB coordinator)
#   - Innr Zigbee GU10 Smart Bulbs (4x, already paired)
#
# What this installs:
#   1. Mosquitto MQTT broker (via Homebrew)
#   2. Zigbee2MQTT (bridges Zigbee devices to MQTT)
#   3. Python aiomqtt dependency in backend venv
#   4. Zigbee2MQTT configuration with pre-paired bulb device IDs
#
# Usage:
#   chmod +x scripts/setup_zigbee_iot.sh
#   ./scripts/setup_zigbee_iot.sh
#
# After running:
#   - Mosquitto runs as a background service on port 1883
#   - Zigbee2MQTT web UI available at http://localhost:8080
#   - Start Zigbee2MQTT: cd ~/zigbee2mqtt && npm start
#   - Backend connects via aiomqtt on localhost:1883
# ==============================================================================

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log()   { echo -e "${GREEN}[OMNI IoT]${NC} $1"; }
warn()  { echo -e "${YELLOW}[OMNI IoT]${NC} $1"; }
error() { echo -e "${RED}[OMNI IoT]${NC} $1"; }

# ---------- Step 0: Detect SONOFF dongle ----------
log "Detecting SONOFF ZBDongle-E..."
DONGLE_PORT=""
for port in /dev/tty.usbserial-*; do
    if [ -e "$port" ]; then
        DONGLE_PORT="$port"
        break
    fi
done

if [ -z "$DONGLE_PORT" ]; then
    error "No USB serial device found. Plug in the SONOFF ZBDongle-E and re-run."
    exit 1
fi
log "Found dongle at: $DONGLE_PORT"

# ---------- Step 1: Install Mosquitto ----------
log "Installing Mosquitto MQTT broker..."
if command -v mosquitto &> /dev/null; then
    log "Mosquitto already installed."
else
    brew install mosquitto
fi

log "Starting Mosquitto service..."
brew services start mosquitto 2>/dev/null || true
sleep 1

# Verify Mosquitto is running
if brew services list | grep mosquitto | grep -q started; then
    log "Mosquitto is running on port 1883."
else
    error "Failed to start Mosquitto. Check: brew services list"
    exit 1
fi

# ---------- Step 2: Install Zigbee2MQTT ----------
Z2M_DIR="$HOME/zigbee2mqtt"

if [ -d "$Z2M_DIR" ]; then
    log "Zigbee2MQTT directory exists at $Z2M_DIR."
else
    log "Cloning Zigbee2MQTT..."
    git clone --depth 1 https://github.com/Koenkk/zigbee2mqtt.git "$Z2M_DIR"
fi

log "Installing Zigbee2MQTT dependencies (this may take a few minutes)..."
cd "$Z2M_DIR"
npm ci
log "Building Zigbee2MQTT..."
npm run build

# ---------- Step 3: Configure Zigbee2MQTT ----------
log "Writing Zigbee2MQTT configuration..."
mkdir -p "$Z2M_DIR/data"

cat > "$Z2M_DIR/data/configuration.yaml" << YAML
mqtt:
  base_topic: zigbee2mqtt
  server: mqtt://localhost:1883
serial:
  port: ${DONGLE_PORT}
  adapter: ember
frontend:
  enabled: true
  port: 8080
advanced:
  pan_id: 6236
  network_key:
    - 118
    - 168
    - 193
    - 16
    - 155
    - 83
    - 36
    - 151
    - 173
    - 47
    - 151
    - 238
    - 71
    - 162
    - 202
    - 248
  channel: 11
  log_level: info
  last_seen: ISO_8601
availability:
  enabled: true
version: 5
devices:
  '0xa4c1387e4d5494c9':
    friendly_name: room_bulb_1
  '0xa4c13822778eb599':
    friendly_name: room_bulb_4
  '0xa4c1388d2b44f804':
    friendly_name: room_bulb_2
  '0xa4c138dd71d38c19':
    friendly_name: room_bulb_3
YAML

log "Configuration written with dongle port: $DONGLE_PORT"
log "4 Innr bulbs pre-configured (room_bulb_1 through room_bulb_4)"

# ---------- Step 4: Install Python aiomqtt ----------
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$(dirname "$SCRIPT_DIR")/backend"

if [ -d "$BACKEND_DIR/venv" ]; then
    log "Installing aiomqtt in backend venv..."
    "$BACKEND_DIR/venv/bin/pip" install aiomqtt>=2.0.0
elif [ -f "$BACKEND_DIR/requirements.txt" ]; then
    warn "No venv found at $BACKEND_DIR/venv. Install manually: pip install aiomqtt>=2.0.0"
fi

# ---------- Step 5: Test Zigbee2MQTT startup ----------
log "Starting Zigbee2MQTT for initial test..."
cd "$Z2M_DIR"
timeout 15 npm start > /tmp/zigbee2mqtt_setup.log 2>&1 &
Z2M_PID=$!
sleep 10

if grep -q "Zigbee2MQTT started!" /tmp/zigbee2mqtt_setup.log 2>/dev/null; then
    log "Zigbee2MQTT started successfully!"
    # Check which bulbs came online
    ONLINE_COUNT=$(grep -c '"state":"online"' /tmp/zigbee2mqtt_setup.log 2>/dev/null || echo "0")
    log "$ONLINE_COUNT bulb(s) came online."
else
    warn "Zigbee2MQTT may still be starting. Check: tail -f /tmp/zigbee2mqtt_setup.log"
fi

# Kill test instance
kill $Z2M_PID 2>/dev/null || true
wait $Z2M_PID 2>/dev/null || true

# ---------- Done ----------
echo ""
log "============================================"
log "  OMNI IoT Setup Complete!"
log "============================================"
echo ""
log "To start Zigbee2MQTT:"
echo "  cd ~/zigbee2mqtt && npm start"
echo ""
log "Or run in background:"
echo "  cd ~/zigbee2mqtt && nohup npm start > /tmp/zigbee2mqtt.log 2>&1 &"
echo ""
log "Zigbee2MQTT web UI: http://localhost:8080"
log "MQTT broker: localhost:1883"
echo ""
log "Test a bulb:"
echo "  mosquitto_pub -t 'zigbee2mqtt/room_bulb_1/set' -m '{\"state\": \"ON\", \"color\": {\"r\": 255, \"g\": 0, \"b\": 0}}'"
echo ""
log "Make sure iot_enabled=true in your backend .env or config."
