"""
System-level Mac control via AppleScript and shell commands.
Handles: open apps, type text, press keys, switch apps.
"""

import subprocess
import logging
from urllib.parse import urlparse

from utils import sanitize_applescript_string

logger = logging.getLogger("omnift.executor.system")

KEY_CODES = {
    "return": 36, "enter": 36,
    "tab": 48,
    "space": 49,
    "delete": 51, "backspace": 51,
    "escape": 53, "esc": 53,
    "up": 126, "down": 125, "left": 123, "right": 124,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118,
}


class SystemExecutor:
    """AppleScript-based system control."""

    async def open_app(self, app_name: str) -> dict:
        """Open an application by name."""
        try:
            subprocess.run(["open", "-a", app_name], check=True, timeout=5)
            return {"success": True, "message": f"Opened {app_name}"}
        except subprocess.CalledProcessError:
            return {"success": False, "message": f"Failed to open {app_name}"}

    async def open_url(self, url: str, browser: str | None = None) -> dict:
        """Open a URL in a browser. If browser is specified, forces that app; otherwise uses system default."""
        try:
            if len(url) > 2000:
                return {"success": False, "message": "URL too long"}
            if not url.startswith(("http://", "https://")):
                url = f"https://{url}"
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https"):
                return {"success": False, "message": f"Blocked URL scheme: {parsed.scheme}"}
            cmd = ["open", "-a", browser, url] if browser else ["open", url]
            subprocess.run(cmd, check=True, timeout=5)
            return {"success": True, "message": f"Opened {url}"}
        except subprocess.CalledProcessError:
            return {"success": False, "message": f"Failed to open URL: {url}"}

    async def type_text(self, text: str) -> dict:
        """Type text using keyboard simulation via AppleScript.

        Splits on newlines and presses Return (key code 36) between lines,
        since AppleScript keystroke cannot handle multi-line string literals.
        """
        try:
            lines = text.split("\n")
            for i, line in enumerate(lines):
                if line:
                    escaped = sanitize_applescript_string(line)
                    subprocess.run(
                        ["osascript", "-e",
                         f'tell application "System Events" to keystroke "{escaped}"'],
                        check=True, timeout=10,
                    )
                if i < len(lines) - 1:
                    subprocess.run(
                        ["osascript", "-e",
                         "tell application \"System Events\" to key code 36"],
                        check=True, timeout=5,
                    )
            return {"success": True, "message": f"Typed: {text[:50]}"}
        except subprocess.CalledProcessError as e:
            return {"success": False, "message": f"Failed to type: {e}"}

    async def press_key(self, key: str, modifiers: list[str] | None = None) -> dict:
        """Press a key or key combination."""
        try:
            key_lower = key.lower()
            mod_str = ""
            if modifiers:
                mod_str = " using {" + ", ".join(f"{m} down" for m in modifiers) + "}"

            if key_lower in KEY_CODES:
                code = KEY_CODES[key_lower]
                script = f'tell application "System Events" to key code {code}{mod_str}'
            else:
                escaped = sanitize_applescript_string(key)
                script = f'tell application "System Events" to keystroke "{escaped}"{mod_str}'

            subprocess.run(["osascript", "-e", script], check=True, timeout=5)
            mod_desc = f" + {'+'.join(modifiers)}" if modifiers else ""
            return {"success": True, "message": f"Pressed {key}{mod_desc}"}
        except subprocess.CalledProcessError as e:
            return {"success": False, "message": f"Failed to press key: {e}"}

    async def switch_to_app(self, app_name: str) -> dict:
        """Bring an application to the foreground."""
        try:
            escaped = sanitize_applescript_string(app_name)
            subprocess.run(
                ["osascript", "-e", f'tell application "{escaped}" to activate'],
                check=True, timeout=5,
            )
            return {"success": True, "message": f"Switched to {app_name}"}
        except subprocess.CalledProcessError as e:
            return {"success": False, "message": f"Failed to switch to {app_name}: {e}"}

    async def get_frontmost_app(self) -> str:
        """Get the name of the frontmost application."""
        try:
            result = subprocess.run(
                [
                    "osascript", "-e",
                    'tell application "System Events" to get name of first process whose frontmost is true',
                ],
                capture_output=True, text=True, timeout=5,
            )
            return result.stdout.strip()
        except Exception:
            return "Unknown"
