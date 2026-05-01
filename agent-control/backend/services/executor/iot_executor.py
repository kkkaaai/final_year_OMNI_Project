"""
IoT device control via MQTT and Zigbee2MQTT.
Handles: smart light on/off, brightness, color, party mode.
"""

import asyncio
import json
import logging
import random
import re

import aiomqtt

from config import settings

logger = logging.getLogger("omnift.executor.iot")

# Characters that could cause MQTT topic injection
_TOPIC_UNSAFE = re.compile(r"[/+#\x00]")

ALL_BULBS = ["room_bulb_1", "room_bulb_2", "room_bulb_3", "room_bulb_4"]

PARTY_COLORS = [
    {"r": 255, "g": 0, "b": 0},      # red
    {"r": 0, "g": 255, "b": 0},      # green
    {"r": 0, "g": 0, "b": 255},      # blue
    {"r": 255, "g": 0, "b": 255},    # magenta
    {"r": 255, "g": 255, "b": 0},    # yellow
    {"r": 0, "g": 255, "b": 255},    # cyan
    {"r": 255, "g": 128, "b": 0},    # orange
    {"r": 128, "g": 0, "b": 255},    # purple
]


def _sanitize_device_name(name: str) -> str:
    """Validate and sanitize a device name for use in MQTT topics."""
    name = name.strip()
    if not name or len(name) > 100:
        raise ValueError(f"Invalid device name: '{name[:20]}...'")
    if _TOPIC_UNSAFE.search(name):
        raise ValueError(f"Device name contains unsafe characters: '{name[:20]}'")
    return name


def _clamp(value: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, value))


def _resolve_devices(device: str) -> list[str]:
    """Resolve 'all' to all bulbs, otherwise return single device."""
    if device.lower() in ("all", "all lights", "all_lights", "all bulbs", "all_bulbs"):
        return ALL_BULBS
    return [device]


class IoTExecutor:
    """MQTT-based IoT device control via Zigbee2MQTT."""

    def __init__(self):
        self._broker_host = settings.mqtt_broker_host
        self._broker_port = settings.mqtt_broker_port
        self._base_topic = settings.zigbee2mqtt_base_topic
        self._party_task: asyncio.Task | None = None

    async def light_on(self, device: str) -> dict:
        """Turn a light on. Supports 'all' to control all bulbs in parallel."""
        try:
            devices = _resolve_devices(device)
            devices = [_sanitize_device_name(d) for d in devices]
        except ValueError as e:
            return {"success": False, "message": str(e)}
        results = await self._publish_many(devices, {"state": "ON"})
        names = ", ".join(devices)
        return {"success": all(r["success"] for r in results), "message": f"Turned on: {names}"}

    async def light_off(self, device: str) -> dict:
        """Turn a light off. Supports 'all' to control all bulbs in parallel."""
        self._stop_party()
        try:
            devices = _resolve_devices(device)
            devices = [_sanitize_device_name(d) for d in devices]
        except ValueError as e:
            return {"success": False, "message": str(e)}
        results = await self._publish_many(devices, {"state": "OFF"})
        names = ", ".join(devices)
        return {"success": all(r["success"] for r in results), "message": f"Turned off: {names}"}

    async def light_set(
        self,
        device: str,
        brightness: int | None = None,
        color: dict | None = None,
    ) -> dict:
        """Set light properties (brightness 0-254, color {r,g,b}). Supports 'all'."""
        try:
            devices = _resolve_devices(device)
            devices = [_sanitize_device_name(d) for d in devices]
        except ValueError as e:
            return {"success": False, "message": str(e)}
        payload: dict = {"state": "ON"}

        try:
            if brightness is not None:
                payload["brightness"] = _clamp(int(brightness), 0, 254)

            if color and isinstance(color, dict):
                payload["color"] = {
                    "r": _clamp(int(color.get("r", 255)), 0, 255),
                    "g": _clamp(int(color.get("g", 255)), 0, 255),
                    "b": _clamp(int(color.get("b", 255)), 0, 255),
                }
        except (ValueError, TypeError) as e:
            return {"success": False, "message": f"Invalid light parameters: {e}"}

        parts = []
        if "brightness" in payload:
            parts.append(f"brightness={payload['brightness']}")
        if "color" in payload:
            c = payload["color"]
            parts.append(f"color=({c['r']},{c['g']},{c['b']})")
        detail = ", ".join(parts) if parts else "on"

        results = await self._publish_many(devices, payload)
        names = ", ".join(devices)
        return {"success": all(r["success"] for r in results), "message": f"Set {names}: {detail}"}

    async def party_start(self, interval: float = 1.0) -> dict:
        """Start party mode — cycle random colors on all bulbs continuously."""
        self._stop_party()
        self._party_task = asyncio.create_task(self._party_loop(interval))
        logger.info("Party mode started (interval=%.1fs)", interval)
        return {"success": True, "message": "Party mode started! Colors cycling on all bulbs."}

    async def party_stop(self) -> dict:
        """Stop party mode and set all lights to warm white."""
        self._stop_party()
        warm_white = {"state": "ON", "brightness": 200, "color": {"r": 255, "g": 180, "b": 100}}
        await self._publish_many(ALL_BULBS, warm_white)
        logger.info("Party mode stopped")
        return {"success": True, "message": "Party mode stopped. Lights set to warm white."}

    def _stop_party(self):
        """Cancel the party loop if running."""
        if self._party_task and not self._party_task.done():
            self._party_task.cancel()
            self._party_task = None

    async def _party_loop(self, interval: float):
        """Background loop that cycles random colors on all bulbs."""
        try:
            while True:
                colors = random.sample(PARTY_COLORS, len(ALL_BULBS))
                async with aiomqtt.Client(
                    hostname=self._broker_host,
                    port=self._broker_port,
                ) as client:
                    for bulb, color in zip(ALL_BULBS, colors):
                        topic = f"{self._base_topic}/{bulb}/set"
                        payload = json.dumps({
                            "state": "ON",
                            "brightness": 254,
                            "color": color,
                        })
                        await client.publish(topic, payload)
                await asyncio.sleep(interval)
        except asyncio.CancelledError:
            logger.info("Party loop cancelled")
        except Exception as e:
            logger.error("Party loop error: %s", e)

    async def _publish_many(self, devices: list[str], payload: dict) -> list[dict]:
        """Publish the same payload to multiple devices using a single MQTT connection."""
        message = json.dumps(payload)
        try:
            async with aiomqtt.Client(
                hostname=self._broker_host,
                port=self._broker_port,
            ) as client:
                for device in devices:
                    topic = f"{self._base_topic}/{device}/set"
                    await client.publish(topic, message)
                    logger.info("MQTT publish: %s -> %s", topic, message)
            return [{"success": True, "message": f"Sent to {d}"} for d in devices]
        except Exception as e:
            logger.error("MQTT publish failed: %s", e)
            return [{"success": False, "message": f"MQTT error: {e}"}]
