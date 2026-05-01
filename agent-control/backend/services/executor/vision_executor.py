"""
Vision-based executor -- LAST RESORT ONLY.
Takes a screenshot and can click at coordinates.
Use only when CDP (browser) and Accessibility API (native) won't work.
"""

import subprocess
import base64
import logging

from core.constants import SCREENSHOT_TEMP_PATH

logger = logging.getLogger("omnift.executor.vision")


class VisionExecutor:
    """Screenshot + coordinate click for UI elements unreachable via CDP or AX."""

    async def take_screenshot(self) -> str:
        """Capture the screen, return base64-encoded PNG."""
        try:
            screenshot_path = SCREENSHOT_TEMP_PATH
            subprocess.run(
                ["screencapture", "-x", "-C", screenshot_path],
                check=True, timeout=5,
            )
            with open(screenshot_path, "rb") as f:
                return base64.b64encode(f.read()).decode()
        except Exception as e:
            logger.error(f"Screenshot failed: {e}")
            return ""

    async def analyze_screen(self, screenshot_b64: str, intent: str) -> list[dict]:
        """Vision analysis stub — returns empty results.

        TODO: Implement actual vision analysis (e.g. via multimodal LLM)
        when needed for UI elements not reachable via CDP or AX tree.
        """
        return []

    async def click_at(self, x: int, y: int) -> dict:
        """Click at specific screen coordinates using cliclick or Quartz."""
        try:
            try:
                subprocess.run(["cliclick", f"c:{x},{y}"], check=True, timeout=5)
                return {"success": True, "message": f"Clicked at ({x}, {y})"}
            except FileNotFoundError:
                pass

            script = (
                f'do shell script "python3 -c \\\"'
                f"import Quartz;"
                f"point = ({x}, {y});"
                f"event = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseDown, point, Quartz.kCGMouseButtonLeft);"
                f"Quartz.CGEventPost(Quartz.kCGHIDEventTap, event);"
                f"import time; time.sleep(0.05);"
                f"event = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseUp, point, Quartz.kCGMouseButtonLeft);"
                f"Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)"
                f'\\\"" '
            )
            subprocess.run(["osascript", "-e", script], check=True, timeout=5)
            return {"success": True, "message": f"Clicked at ({x}, {y})"}
        except Exception as e:
            return {"success": False, "message": f"Vision click failed: {e}"}
