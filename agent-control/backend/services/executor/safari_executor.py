"""
Safari browser control via AppleScript + JavaScript injection.
No extension needed -- macOS gives direct JS execution in Safari.

Requires: Safari > Develop > "Allow JavaScript from Apple Events" (one-time setting).
"""

import asyncio
import json
import logging
import re
import time
from urllib.parse import urlparse

from core.constants import CHAR_TYPE_DELAY_S, OMNI_SIGNATURE, SIGNATURE_MIN_LENGTH
from services.executor._browser_common import normalize_selector as _normalize_selector
from utils import sanitize_applescript_string

logger = logging.getLogger("omnift.executor.safari")

JS_EXEC_TIMEOUT = 10
NAV_TIMEOUT = 15


class SafariExecutor:
    """Safari browser control via AppleScript."""

    async def is_connected(self) -> bool:
        """Check if Safari is running and has a window open."""
        try:
            result = await self._run_applescript(
                'tell application "Safari" to get count of documents'
            )
            return int(result.strip()) > 0
        except Exception:
            return False

    async def navigate(self, url: str) -> dict:
        """Navigate the current Safari tab to a URL."""
        if len(url) > 2000:
            return {"success": False, "message": "URL too long"}
        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return {"success": False, "message": f"Blocked URL scheme: {parsed.scheme}"}

        try:
            escaped_url = sanitize_applescript_string(url)
            await self._run_applescript(
                f'tell application "Safari" to set URL of current tab of front window to "{escaped_url}"'
            )
            await self._wait_for_load()
            return {"success": True, "message": f"Navigated to {url}"}
        except Exception as e:
            return {"success": False, "message": f"Navigation failed: {e}"}

    async def click(self, selector: str) -> dict:
        """Click an element using multi-strategy fallback."""
        text_selector = _normalize_selector(selector)

        for attempt in range(2):
            if attempt > 0:
                logger.info("Retrying click after 1s delay (page may still be loading)")
                await asyncio.sleep(1.0)

            result = await self._run_js(self._build_click_js(selector, "css"))
            if result == "true":
                return {"success": True, "message": f"Clicked: {selector}"}

            result = await self._run_js(self._build_click_js(text_selector, "text"))
            if result == "true":
                return {"success": True, "message": f"Clicked text: {text_selector}"}

            result = await self._run_js(self._build_click_js(text_selector, "role"))
            if result == "true":
                return {"success": True, "message": f"Clicked button: {text_selector}"}

        return {"success": False, "message": f"Element not found: {selector}"}

    async def fill(self, selector: str, text: str) -> dict:
        """Type into an input field progressively (character by character).

        For contentEditable elements (like LinkedIn's editor), focuses via JS
        then types character by character via AppleScript for a natural feel.
        Falls back to bulk JS fill for standard input/textarea elements.
        """
        # Append OMNI signature to long-form content, then enforce length cap
        if len(text) >= SIGNATURE_MIN_LENGTH:
            text = text + OMNI_SIGNATURE
        if len(text) > 2000:
            text = text[:2000]

        text_selector = _normalize_selector(selector)
        is_editable = await self._is_contenteditable(text_selector)
        if is_editable:
            logger.info("Detected contenteditable for '%s', using progressive typing", text_selector)
            focused = await self._focus_input_for_typing(text_selector)
            if focused:
                return await self._type_progressive_applescript(text)

        # Standard inputs: try JS fill, then progressive fallback
        for attempt in range(2):
            if attempt > 0:
                await asyncio.sleep(1.0)

            for strategy in ("css", "placeholder", "label"):
                result = await self._run_js(self._build_fill_js(selector, text, strategy))
                if result == "true":
                    return {"success": True, "message": f"Filled '{selector}' with: {text[:50]}"}

        # Last resort: focus + progressive type
        focused = await self._focus_input_for_typing(text_selector)
        if focused:
            return await self._type_progressive_applescript(text)

        return {"success": False, "message": f"Input not found: {selector}"}

    async def get_snapshot(self) -> dict:
        """Get page info (URL, title, and visible text elements)."""
        try:
            url = await self._get_url()
            title = await self._get_title()
            snapshot_js = """(() => {
                const items = [];
                const els = document.querySelectorAll(
                    'a, button, input, textarea, select, [role="button"], [role="link"], ' +
                    '[role="textbox"], [role="searchbox"], h1, h2, h3, label'
                );
                for (const el of els) {
                    if (el.offsetParent === null && !el.offsetHeight) continue;
                    const role = el.getAttribute('role') || el.tagName.toLowerCase();
                    const name = el.getAttribute('aria-label') || el.textContent?.trim().slice(0, 100) || '';
                    const value = el.value || '';
                    if (!name && !value) continue;
                    const entry = { role };
                    if (name) entry.name = name;
                    if (value) entry.value = value;
                    if (el.tagName === 'A' && el.href) entry.href = el.href;
                    items.push(entry);
                }
                return JSON.stringify(items);
            })()"""
            raw = await self._run_js(snapshot_js)
            snapshot = json.loads(raw) if raw else []
            return {
                "success": True,
                "message": f"Snapshot of {title}",
                "snapshot": snapshot,
                "url": url,
                "title": title,
            }
        except Exception as e:
            return {"success": False, "message": f"Snapshot failed: {e}", "snapshot": None}

    async def wait(self, seconds: float = 1.0) -> dict:
        """Wait for a specified time."""
        await asyncio.sleep(seconds)
        return {"success": True, "message": f"Waited {seconds}s"}

    async def get_page_url(self) -> str | None:
        """Get the current page URL."""
        try:
            return await self._get_url()
        except Exception:
            return None

    # -- Private helpers --

    async def _is_contenteditable(self, selector: str) -> bool:
        """Check if the target element is a contenteditable div (not input/textarea)."""
        escaped = self._escape_for_js(selector)
        js = f"""(() => {{
            var el = null;
            try {{ el = document.querySelector('{escaped}'); }} catch(e) {{}}
            if (!el) {{
                var all = document.querySelectorAll('[contenteditable="true"], [role="textbox"]');
                var target = '{escaped}'.toLowerCase();
                for (var item of all) {{
                    var al = (item.getAttribute('aria-label') || '').toLowerCase();
                    var name = (item.getAttribute('name') || '').toLowerCase();
                    if (al.indexOf(target) !== -1 || name.indexOf(target) !== -1) {{ el = item; break; }}
                }}
            }}
            if (!el) return 'false';
            return el.isContentEditable && el.tagName !== 'INPUT' && el.tagName !== 'TEXTAREA' ? 'true' : 'false';
        }})()"""
        result = await self._run_js(js)
        return result == "true"

    async def _focus_input_for_typing(self, selector: str) -> bool:
        """Try to focus an input element via JS so we can type via AppleScript.

        Also selects all existing text so the next keystroke replaces it,
        just like a human would Cmd+A before retyping.
        """
        escaped = self._escape_for_js(selector)
        focus_js = f"""(() => {{
            var el = null;
            try {{ el = document.querySelector('{escaped}'); }} catch(e) {{}}
            if (!el) {{
                var all = document.querySelectorAll('input, textarea, [contenteditable="true"], [role="textbox"], [role="searchbox"], [role="combobox"]');
                var target = '{escaped}'.toLowerCase();
                for (var item of all) {{
                    var ariaLabel = (item.getAttribute('aria-label') || '').toLowerCase();
                    var placeholder = (item.getAttribute('placeholder') || '').toLowerCase();
                    var name = (item.getAttribute('name') || '').toLowerCase();
                    if (ariaLabel.indexOf(target) !== -1 || placeholder.indexOf(target) !== -1 || name.indexOf(target) !== -1) {{
                        el = item; break;
                    }}
                }}
            }}
            if (!el) {{
                var visible = document.querySelectorAll('input[type="text"], input[type="search"], input:not([type]), textarea');
                for (var candidate of visible) {{
                    if (candidate.offsetParent !== null || candidate.offsetHeight > 0) {{ el = candidate; break; }}
                }}
            }}
            if (!el) return 'false';
            el.scrollIntoView({{ block: 'center', behavior: 'instant' }});
            el.focus();
            el.click();
            if (el.isContentEditable) {{
                document.execCommand('selectAll', false, null);
            }} else if (el.select) {{
                el.select();
            }}
            return 'true';
        }})()"""
        result = await self._run_js(focus_js)
        if result == "true":
            await asyncio.sleep(0.2)
            return True
        return False

    async def _type_via_applescript(self, text: str) -> dict:
        """Type text into the currently focused element via AppleScript keystroke."""
        if len(text) > 2000:
            text = text[:2000]
        escaped = sanitize_applescript_string(text)
        try:
            await self._run_applescript(
                f'tell application "System Events" to keystroke "{escaped}"'
            )
            return {"success": True, "message": f"Typed via keystroke: {text[:50]}"}
        except Exception as e:
            return {"success": False, "message": f"Keystroke failed: {e}"}

    async def _type_progressive_applescript(self, text: str) -> dict:
        """Type text character by character via AppleScript for a natural typing feel."""
        if len(text) > 2000:
            text = text[:2000]
        # Replace newlines with a Unicode placeholder before AppleScript embedding
        # (raw \n in a double-quoted AppleScript string terminates the string)
        newline_placeholder = "\u23CE"  # ⏎ RETURN SYMBOL
        text_safe = text.replace("\n", newline_placeholder)
        escaped = sanitize_applescript_string(text_safe)
        script = f"""
tell application "System Events"
    set theText to "{escaped}"
    repeat with i from 1 to count of theText
        set c to character i of theText
        if c is equal to "\u23CE" then
            key code 36
        else
            keystroke c
        end if
        delay {CHAR_TYPE_DELAY_S}
    end repeat
end tell"""
        try:
            logger.info(f"Progressive typing {len(text)} chars via AppleScript")
            timeout = max(15.0, len(text) * (CHAR_TYPE_DELAY_S + 0.02))
            proc = await asyncio.create_subprocess_exec(
                "osascript", "-e", script,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=timeout
            )
            if proc.returncode != 0:
                error = stderr.decode().strip()
                logger.warning(f"Progressive typing failed: {error}")
                return await self._type_via_applescript(text)
            return {"success": True, "message": f"Typed '{text[:50]}' progressively"}
        except asyncio.TimeoutError:
            logger.warning("Progressive typing timed out, falling back to bulk")
            return await self._type_via_applescript(text)
        except Exception as e:
            return {"success": False, "message": f"Progressive typing failed: {e}"}

    async def _get_url(self) -> str:
        result = await self._run_applescript(
            'tell application "Safari" to get URL of current tab of front window'
        )
        return result.strip()

    async def _get_title(self) -> str:
        result = await self._run_applescript(
            'tell application "Safari" to get name of current tab of front window'
        )
        return result.strip()

    async def _wait_for_load(self, timeout: float = 10.0):
        """Poll Safari until the page finishes loading."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                result = await self._run_js("document.readyState")
                if result in ("complete", "interactive"):
                    return
            except Exception:
                pass
            await asyncio.sleep(0.3)

    async def _run_applescript(self, script: str) -> str:
        """Execute AppleScript asynchronously (non-blocking)."""
        proc = await asyncio.create_subprocess_exec(
            "osascript", "-e", script,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=NAV_TIMEOUT)
        if proc.returncode != 0:
            raise RuntimeError(stderr.decode().strip())
        return stdout.decode()

    async def _run_js(self, js: str) -> str | None:
        """Execute JavaScript in Safari's current tab via AppleScript.

        The JS is embedded in a double-quoted AppleScript string,
        so we escape backslashes, double-quotes, and newlines for the AppleScript layer.
        Internal JS strings use single quotes (escaped by _escape_for_js).
        """
        escaped_js = (
            js.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("\n", " ")
            .replace("\r", " ")
        )
        script = (
            f'tell application "Safari" to do JavaScript "{escaped_js}" '
            f'in current tab of front window'
        )
        try:
            result = await self._run_applescript(script)
            return result.strip()
        except Exception as e:
            logger.debug(f"JS execution failed: {e}")
            return None

    def _escape_for_js(self, s: str) -> str:
        """Escape a string for safe insertion into a JS single-quoted string.

        Does NOT escape double-quotes, since the JS strings use single quotes.
        Double-quotes are handled at the AppleScript layer in _run_js().
        """
        if len(s) > 500:
            s = s[:500]
        return (
            s.replace("\\", "\\\\")
            .replace("'", "\\'")
            .replace("\n", "\\n")
            .replace("\r", "\\r")
            .replace("\t", "\\t")
            .replace("$", "\\$")
            .replace("`", "\\`")
        )

    def _build_click_js(self, selector: str, strategy: str) -> str:
        escaped = self._escape_for_js(selector)

        if strategy == "text":
            return f"""(() => {{
                const target = '{escaped}'.toLowerCase();
                const candidates = document.querySelectorAll('a, button, input, textarea, select, [role="button"], [role="link"], [role="textbox"], [role="searchbox"], [role="combobox"]');
                for (const el of candidates) {{
                    if (el.textContent.trim().toLowerCase().includes(target) ||
                        (el.value && el.value.toLowerCase().includes(target)) ||
                        (el.getAttribute('aria-label') || '').toLowerCase().includes(target) ||
                        (el.getAttribute('placeholder') || '').toLowerCase().includes(target) ||
                        (el.getAttribute('name') || '').toLowerCase().includes(target) ||
                        (el.getAttribute('title') || '').toLowerCase().includes(target)) {{
                        el.scrollIntoView({{ block: 'center', behavior: 'instant' }});
                        el.focus();
                        el.click();
                        return 'true';
                    }}
                }}
                return 'false';
            }})()"""

        if strategy == "role":
            return f"""(() => {{
                var target = '{escaped}'.toLowerCase();
                var allInteractive = document.querySelectorAll('button, input, textarea, select, [role="button"], [role="textbox"], [role="searchbox"], [role="combobox"]');
                var el = null;
                for (var item of allInteractive) {{
                    var ariaLabel = (item.getAttribute('aria-label') || '').toLowerCase();
                    var placeholder = (item.getAttribute('placeholder') || '').toLowerCase();
                    var name = (item.getAttribute('name') || '').toLowerCase();
                    var text = item.textContent.trim().toLowerCase();
                    if (ariaLabel.indexOf(target) !== -1 || placeholder.indexOf(target) !== -1 || name.indexOf(target) !== -1 || text.indexOf(target) !== -1) {{
                        el = item; break;
                    }}
                }}
                if (!el) return 'false';
                el.scrollIntoView({{ block: 'center', behavior: 'instant' }});
                el.focus();
                el.click();
                return 'true';
            }})()"""

        return f"""(() => {{
            let el = null;
            try {{ el = document.querySelector('{escaped}'); }} catch(e) {{}}
            if (!el) return 'false';
            el.scrollIntoView({{ block: 'center', behavior: 'instant' }});
            el.click();
            return 'true';
        }})()"""

    def _build_fill_js(self, selector: str, value: str, strategy: str) -> str:
        escaped_sel = self._escape_for_js(selector)
        json_val = json.dumps(value[:500])

        fill_logic = f"""
            el.scrollIntoView({{ block: 'center', behavior: 'instant' }});
            el.focus();
            el.click();
            if (el.isContentEditable) {{
                el.innerText = {json_val};
                el.dispatchEvent(new Event('input', {{ bubbles: true }}));
            }} else {{
                var proto = el.tagName === 'TEXTAREA' ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
                var nativeSetter = Object.getOwnPropertyDescriptor(proto, 'value');
                if (nativeSetter && nativeSetter.set) {{ nativeSetter.set.call(el, {json_val}); }}
                else {{ el.value = {json_val}; }}
                el.dispatchEvent(new Event('input', {{ bubbles: true }}));
                el.dispatchEvent(new Event('change', {{ bubbles: true }}));
            }}
            return 'true';"""

        if strategy == "placeholder":
            return f"""(() => {{
                var target = '{escaped_sel}'.toLowerCase();
                var el = null;
                var inputs = document.querySelectorAll('input, textarea, [contenteditable="true"]');
                for (var item of inputs) {{
                    var ph = (item.getAttribute('placeholder') || '').toLowerCase();
                    var al = (item.getAttribute('aria-label') || '').toLowerCase();
                    if (ph.indexOf(target) !== -1 || al.indexOf(target) !== -1) {{ el = item; break; }}
                }}
                if (!el) return 'false';
                {fill_logic}
            }})()"""

        if strategy == "label":
            return f"""(() => {{
                var target = '{escaped_sel}'.toLowerCase();
                var labels = document.querySelectorAll('label');
                for (var label of labels) {{
                    if (label.textContent.toLowerCase().indexOf(target) !== -1) {{
                        var el = label.htmlFor ? document.getElementById(label.htmlFor) : label.querySelector('input, textarea, select, [contenteditable="true"]');
                        if (el) {{ {fill_logic} }}
                    }}
                }}
                var inputs = document.querySelectorAll('input, textarea, [contenteditable="true"]');
                var el = null;
                for (var item of inputs) {{
                    var al = (item.getAttribute('aria-label') || '').toLowerCase();
                    if (al.indexOf(target) !== -1) {{ el = item; break; }}
                }}
                if (!el) return 'false';
                {fill_logic}
            }})()"""

        return f"""(() => {{
            let el = null;
            try {{ el = document.querySelector('{escaped_sel}'); }} catch(e) {{}}
            if (!el) try {{ el = document.querySelector('textarea{escaped_sel}'); }} catch(e) {{}}
            if (!el) try {{ el = document.querySelector('input{escaped_sel}'); }} catch(e) {{}}
            if (!el) {{
                var nameMatch = '{escaped_sel}'.match(/\\[name=["']?([^"'\\]]+)["']?\\]/);
                if (nameMatch) {{
                    var fieldName = nameMatch[1].toLowerCase();
                    var candidates = document.querySelectorAll('input, textarea, [contenteditable="true"], [role="textbox"]');
                    for (var c of candidates) {{
                        var al = (c.getAttribute('aria-label') || '').toLowerCase();
                        var nm = (c.getAttribute('name') || '').toLowerCase();
                        var ph = (c.getAttribute('placeholder') || '').toLowerCase();
                        if (al === fieldName || nm === fieldName || ph === fieldName || al.indexOf(fieldName) !== -1) {{ el = c; break; }}
                    }}
                }}
            }}
            if (!el) return 'false';
            {fill_logic}
        }})()"""
