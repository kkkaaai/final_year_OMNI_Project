"""
Peekaboo CLI executor -- macOS Accessibility via Peekaboo.
Replaces the AppleScript-based AccessibilityExecutor with full AX tree traversal,
element-targeted clicking, and keyboard control.

Requires: Peekaboo v3+ installed via Homebrew (/opt/homebrew/bin/peekaboo)
           + Screen Recording permission for `see` command.
"""

import asyncio
import json
import logging
import os
import re
import shutil

from config import settings

logger = logging.getLogger("omnift.executor.peekaboo")


def _find_peekaboo() -> str:
    """Find peekaboo binary: bundled inside .app first, then system PATH."""
    # Bundled path: Resources/bin/peekaboo (relative to Resources/backend/services/executor/)
    bundled = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))))), "bin", "peekaboo")
    if os.path.isfile(bundled) and os.access(bundled, os.X_OK):
        return bundled
    return shutil.which("peekaboo") or "/opt/homebrew/bin/peekaboo"


PEEKABOO_PATH = _find_peekaboo()
MAX_ARG_LENGTH = 500
MAX_TEXT_LENGTH = 5000

ALLOWED_KEYS = {
    "return", "enter", "tab", "escape", "space", "delete", "backspace",
    "forward_delete", "clear",
    "up", "down", "left", "right", "home", "end", "pageup", "pagedown",
    "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12",
}

ALLOWED_HOTKEY_PARTS = ALLOWED_KEYS | {
    "cmd", "shift", "alt", "option", "ctrl", "fn",
    *"abcdefghijklmnopqrstuvwxyz",
    *"0123456789",
    "arrow_up", "arrow_down", "arrow_left", "arrow_right",
}


class PeekabooExecutor:
    """macOS Accessibility via Peekaboo CLI -- replaces AppleScript-based AccessibilityExecutor."""

    def __init__(self):
        self._available: bool | None = None

    # ------------------------------------------------------------------
    # Availability
    # ------------------------------------------------------------------

    async def is_available(self) -> bool:
        """Check if Peekaboo CLI is installed and functional."""
        if self._available is not None:
            return self._available
        if not shutil.which(PEEKABOO_PATH):
            logger.warning("Peekaboo CLI not found at %s", PEEKABOO_PATH)
            self._available = False
            return False
        result = await self._run(["--version"])
        self._available = result["success"]
        if not self._available:
            logger.warning("Peekaboo CLI not functional: %s", result.get("message"))
        return self._available

    def reset_availability_cache(self):
        """Reset cached availability (e.g., after user grants permission)."""
        self._available = None

    # ------------------------------------------------------------------
    # Vision / AX tree
    # ------------------------------------------------------------------

    async def see(self, app: str | None = None) -> dict:
        """Capture AX tree snapshot. Returns parsed Peekaboo JSON.

        Uses a shorter timeout (15s) than action commands (30s). Complex apps
        like Mail have large AX trees that need time, but we don't want to
        block the entire turn if it's truly stuck.
        """
        args = ["see", "--json"]
        if app:
            args += ["--app", _sanitize_app(app)]
        return await self._run(args, timeout_override=15.0)

    # ------------------------------------------------------------------
    # Click
    # ------------------------------------------------------------------

    async def click_element(self, target: str, app: str | None = None) -> dict:
        """Click by element ID (B1, T2) or fuzzy text query."""
        if not target:
            return {"success": False, "message": "No click target specified"}

        clean = _sanitize(target)
        if _is_element_id(clean):
            args = ["click", "--on", clean]
        else:
            args = ["click", clean]
        if app:
            args += ["--app", _sanitize_app(app)]
        result = await self._run(args)
        if result["success"]:
            result["message"] = f"Clicked '{target}'"
            if app:
                result["message"] += f" in {app}"
        return result

    async def click_at(self, x: int, y: int, app: str | None = None) -> dict:
        """Click at coordinates with AX snap-to-element."""
        if not (0 <= x <= 7680 and 0 <= y <= 4320):
            return {"success": False, "message": f"Coordinates out of bounds: {x},{y}"}
        args = ["click", "--coords", f"{x},{y}"]
        if app:
            args += ["--app", _sanitize_app(app)]
        result = await self._run(args)
        if result["success"]:
            result["message"] = f"Clicked at ({x}, {y})"
        return result

    # ------------------------------------------------------------------
    # Keyboard
    # ------------------------------------------------------------------

    async def type_text(self, text: str) -> dict:
        """Type text into the focused element."""
        cleaned = _sanitize_text(text)
        if not cleaned:
            return {"success": False, "message": "Empty text"}
        result = await self._run(["type", cleaned])
        if result["success"]:
            result["message"] = f"Typed {len(cleaned)} chars"
        return result

    async def press_key(self, key: str, count: int = 1) -> dict:
        """Press a special key."""
        lowered = key.lower()
        if lowered not in ALLOWED_KEYS:
            return {"success": False, "message": f"Unknown key: {key}"}
        args = ["press", lowered]
        if count > 1:
            args += ["--count", str(min(count, 50))]
        return await self._run(args)

    async def hotkey(self, keys: str) -> dict:
        """Press keyboard shortcut (e.g., 'cmd,c' or 'cmd,shift,t')."""
        parts = keys.lower().replace(" ", ",").split(",")
        parts = [p.strip() for p in parts if p.strip()]
        if not parts or len(parts) > 4:
            return {"success": False, "message": f"Invalid hotkey: {keys}"}
        if not all(p in ALLOWED_HOTKEY_PARTS for p in parts):
            return {"success": False, "message": f"Invalid hotkey: {keys}"}
        return await self._run(["hotkey", ",".join(parts)])

    # ------------------------------------------------------------------
    # Scroll
    # ------------------------------------------------------------------

    async def scroll(self, direction: str, amount: int = 3, app: str | None = None) -> dict:
        """Scroll in a direction."""
        d = direction.lower()
        if d not in ("up", "down", "left", "right"):
            return {"success": False, "message": f"Invalid scroll direction: {direction}"}
        args = ["scroll", "--direction", d, "--amount", str(min(max(amount, 1), 100))]
        if app:
            args += ["--app", _sanitize_app(app)]
        return await self._run(args)

    # ------------------------------------------------------------------
    # AX convenience (matches old AccessibilityExecutor interface)
    # ------------------------------------------------------------------

    async def focus_element(self, target: str, app: str | None = None) -> dict:
        """Focus an element by clicking it (delegates to click_element)."""
        result = await self.click_element(target, app)
        if result["success"]:
            result["message"] = f"Focused '{target}'" + (f" in {app}" if app else "")
        return result

    async def read_element(self, target: str, app: str | None = None) -> dict:
        """Read element value via see + filter for matching label."""
        see_result = await self.see(app)
        if not see_result["success"]:
            return see_result

        data = see_result.get("data") or {}
        elements = data.get("ui_elements", [])
        target_lower = target.lower()

        for el in elements:
            label = el.get("title") or el.get("label") or el.get("description") or ""
            if target_lower in label.lower():
                value = el.get("value", label)
                return {
                    "success": True,
                    "message": f"Read '{target}' in {app or 'frontmost'}",
                    "value": str(value),
                    "element": el,
                }

        return {"success": False, "message": f"Element '{target}' not found in {app or 'frontmost'}"}

    # ------------------------------------------------------------------
    # Process runner
    # ------------------------------------------------------------------

    async def _run(self, args: list[str], timeout_override: float | None = None) -> dict:
        """Run peekaboo subprocess with timeout. Returns standardized result dict."""
        timeout = timeout_override or getattr(settings, "peekaboo_timeout", 30.0)
        try:
            proc = await asyncio.create_subprocess_exec(
                PEEKABOO_PATH, *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            logger.info("peekaboo %s", " ".join(args))
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)

            stdout_str = stdout.decode("utf-8", errors="replace")
            stderr_str = stderr.decode("utf-8", errors="replace")

            try:
                parsed = json.loads(stdout_str)
                success = parsed.get("success", proc.returncode == 0)
                data = parsed.get("data")
                error_msg = None
                if not success:
                    err_obj = parsed.get("error", {})
                    error_msg = err_obj.get("message") if isinstance(err_obj, dict) else str(err_obj)

                result = {
                    "success": success,
                    "message": "OK" if success else (error_msg or stderr_str or "Command failed"),
                    "data": data,
                }
                if data and isinstance(data, dict):
                    result["snapshot_id"] = data.get("snapshot_id")

                msg_lower = result["message"].lower()
                if "permission" in msg_lower or "screen recording" in msg_lower:
                    result["permission_error"] = True
                    logger.warning("Peekaboo permission issue: %s", result["message"])

                return result

            except (json.JSONDecodeError, ValueError):
                if proc.returncode == 0:
                    return {"success": True, "message": stdout_str.strip() or "OK"}
                return {"success": False, "message": stderr_str.strip() or stdout_str.strip() or "Command failed"}

        except asyncio.TimeoutError:
            logger.error("Peekaboo timed out after %.0fs: %s", timeout, " ".join(args))
            return {"success": False, "message": f"Peekaboo timed out after {timeout}s"}
        except FileNotFoundError:
            logger.error("Peekaboo CLI not found at %s", PEEKABOO_PATH)
            return {"success": False, "message": f"Peekaboo CLI not found at {PEEKABOO_PATH}"}
        except Exception as e:
            logger.error("Peekaboo error: %s", e)
            return {"success": False, "message": f"Peekaboo error: {e}"}


# ------------------------------------------------------------------
# Input sanitization (module-level helpers)
# ------------------------------------------------------------------

def _sanitize(value: str) -> str:
    """Strip control characters and enforce length limit."""
    cleaned = "".join(c for c in value if c.isprintable() or c == " ")
    return cleaned[:MAX_ARG_LENGTH]


def _sanitize_app(value: str) -> str:
    """Sanitize app name -- allow only alphanumeric, spaces, periods, hyphens."""
    cleaned = re.sub(r"[^a-zA-Z0-9 .\-]", "", value)
    return cleaned[:100]


def _sanitize_text(value: str) -> str:
    """Sanitize text for typing -- allow newlines/tabs."""
    cleaned = "".join(c for c in value if c.isprintable() or c in "\n\t\r")
    return cleaned[:MAX_TEXT_LENGTH]


def _is_element_id(value: str) -> bool:
    """Check if value looks like a Peekaboo element ID (e.g., B1, T2, S14)."""
    return (
        len(value) <= 6
        and len(value) >= 2
        and value[0].isalpha()
        and value[1:].isdigit()
    )
