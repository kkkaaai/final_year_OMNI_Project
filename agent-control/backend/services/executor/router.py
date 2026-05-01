"""
Executor Router -- routes each planned action to the correct executor
and orchestrates sequential execution of action plans.
"""

import asyncio
import json
import logging

from config import settings
from models.schemas import PlannedAction, ActionType, ActionResult
from services.executor.system_executor import SystemExecutor
from services.executor.browser_executor import BrowserExecutor
from services.executor.safari_executor import SafariExecutor
from services.executor.peekaboo_executor import PeekabooExecutor
from services.executor.vision_executor import VisionExecutor
from services.executor.iot_executor import IoTExecutor
from services.executor.verification import ActionVerifier

logger = logging.getLogger("omnift.executor.router")

BROWSER_APPS = {
    "Google Chrome", "Safari", "Firefox", "Arc", "Brave Browser",
    "Microsoft Edge", "Opera", "Vivaldi", "Chrome",
}

SAFARI_APPS = {"Safari"}

VERIFIABLE_ACTIONS = {
    ActionType.BROWSER_CLICK, ActionType.BROWSER_FILL,
    ActionType.AX_CLICK, ActionType.AX_FOCUS,
    ActionType.VISION_CLICK,
}


class ExecutorRouter:
    """Route actions to the appropriate executor and run them in sequence."""

    def __init__(self):
        self.system = SystemExecutor()
        self.browser = BrowserExecutor()
        self.safari = SafariExecutor()
        self.peekaboo = PeekabooExecutor()
        self.vision = VisionExecutor()
        self.iot = IoTExecutor()
        self._active_browser: str | None = None

    @property
    def active_browser(self) -> str | None:
        """The currently detected browser, set after system_open_url."""
        return self._active_browser

    async def execute_plan(
        self,
        actions: list[PlannedAction],
        frontmost_app: str = "",
        verification_level: str = "cheap",
    ) -> list[ActionResult]:
        """Execute a full action plan step by step. Stops on failure.

        verification_level: "off" | "cheap" (AX+DOM diff) | "full" (+ Vision)
        """
        self._active_browser = frontmost_app if frontmost_app in BROWSER_APPS else None
        is_browser = frontmost_app in BROWSER_APPS
        results = []

        verifier = ActionVerifier(
            self.peekaboo, self._get_browser_executor()
        )
        last_after_state = None

        for i, action in enumerate(actions):
            logger.info("Step %d/%d: %s", i + 1, len(actions), action.description)

            needs_verify = (
                verification_level != "off"
                and action.type in VERIFIABLE_ACTIONS
            )

            before = None
            if needs_verify:
                before = last_after_state or await verifier.capture_before_state(
                    app=action.app or frontmost_app, is_browser=is_browser
                )

            result = await self._execute_single(action)

            verified = None
            verification_details = None
            if needs_verify and before and result.get("success"):
                await asyncio.sleep(0.3)
                verification = await verifier.verify_action(
                    before=before,
                    action_description=action.description,
                    app=action.app or frontmost_app,
                    is_browser=is_browser,
                    verification_level=verification_level,
                )
                verified = verification.verified
                verification_details = verification.details
                last_after_state = verification.after_state

                if not verification.verified:
                    logger.warning(
                        "Unverified action: %s (%s)", action.description, verification.details
                    )
                    result["message"] += " [UNVERIFIED]"
                else:
                    logger.info(
                        "Verified (%s, %s): %s",
                        verification.tier_used, verification.confidence, action.description,
                    )
            else:
                last_after_state = None

            results.append(ActionResult(
                action_type=action.type,
                target=action.target,
                success=result["success"],
                message=result["message"],
                verified=verified,
                verification_details=verification_details,
            ))

            if not result["success"]:
                logger.warning("Action failed: %s -- %s", action.description, result["message"])
                break

            await asyncio.sleep(0.2)

        return results

    async def execute_single(self, action: PlannedAction) -> dict:
        """Route a single action to the correct executor. Public API for agentic loop."""
        return await self._execute_single(action)

    async def _execute_single(self, action: PlannedAction) -> dict:
        """Route a single action to the correct executor."""
        match action.type:
            case ActionType.SYSTEM_OPEN:
                return await self.system.open_app(action.value)
            case ActionType.SYSTEM_OPEN_URL:
                result = await self.system.open_url(action.value, browser=self._active_browser)
                if result["success"]:
                    await self._detect_active_browser()
                return result
            case ActionType.SYSTEM_TYPE:
                return await self.system.type_text(action.value)
            case ActionType.SYSTEM_KEY:
                return await self.system.press_key(action.value, action.modifiers)
            case ActionType.SYSTEM_SWITCH:
                return await self.system.switch_to_app(action.app or action.value)

            case ActionType.BROWSER_NAVIGATE:
                url = action.value or ""
                upper = url.upper()
                if not url or any(p in upper for p in ("PLACEHOLDER", "FIRST_", "SECOND_", "THIRD_", "VIDEO_HREF", "_HREF", "TBD")):
                    logger.warning("Skipping browser_navigate with placeholder URL: %s", url)
                    return {"success": True, "message": f"Skipped placeholder URL: {url}"}
                b = self._get_browser_executor()
                result = await b.navigate(url)
                if not result["success"] and url:
                    logger.info("Browser executor failed, falling back to system open for URL")
                    result = await self.system.open_url(url)
                    if result["success"]:
                        await self._detect_active_browser()
                    return result
                return result
            case ActionType.BROWSER_CLICK:
                result = await self._get_browser_executor().click(action.target)
                if not result.get("success") and await self.peekaboo.is_available():
                    logger.info("Browser click failed for '%s', falling back to Peekaboo AX", action.target)
                    result = await self.peekaboo.click_element(action.target, action.app)
                return result
            case ActionType.BROWSER_FILL:
                return await self._get_browser_executor().fill(action.target, action.value)
            case ActionType.BROWSER_SNAPSHOT:
                return await self._get_browser_executor().get_snapshot()
            case ActionType.BROWSER_WAIT:
                return await self._get_browser_executor().wait(action.wait_seconds or 1.0)

            case ActionType.AX_CLICK:
                result = await self.peekaboo.click_element(action.target, action.app)
                if not result.get("success") and self._active_browser:
                    logger.info("Peekaboo AX click failed, trying browser DOM")
                    result = await self._get_browser_executor().click(action.target)
                return result
            case ActionType.AX_FOCUS:
                return await self.peekaboo.focus_element(action.target, action.app)
            case ActionType.AX_READ:
                return await self.peekaboo.read_element(action.target, action.app)

            case ActionType.VISION_ANALYZE:
                screenshot = await self.vision.take_screenshot()
                if screenshot:
                    elements = await self.vision.analyze_screen(screenshot, action.description)
                    return {"success": True, "message": "Screen analyzed", "elements": elements}
                return {"success": False, "message": "Screenshot failed"}

            case ActionType.VISION_CLICK:
                if action.target and "," in action.target:
                    try:
                        parts = action.target.split(",", maxsplit=1)
                        x, y = int(parts[0].strip()), int(parts[1].strip())
                        if await self.peekaboo.is_available():
                            result = await self.peekaboo.click_at(x, y, action.app)
                            if result.get("success"):
                                return result
                            logger.info("Peekaboo coord click failed at (%d,%d), trying vision", x, y)
                        return await self.vision.click_at(x, y)
                    except (ValueError, IndexError):
                        return {"success": False, "message": f"Invalid coordinates: {action.target}"}
                return {"success": False, "message": "Invalid coordinates"}

            case ActionType.IOT_LIGHT_ON:
                if not settings.iot_enabled:
                    return {"success": False, "message": "IoT is disabled"}
                return await self.iot.light_on(action.target)
            case ActionType.IOT_LIGHT_OFF:
                if not settings.iot_enabled:
                    return {"success": False, "message": "IoT is disabled"}
                return await self.iot.light_off(action.target)
            case ActionType.IOT_LIGHT_SET:
                if not settings.iot_enabled:
                    return {"success": False, "message": "IoT is disabled"}
                try:
                    params = json.loads(action.value) if action.value else {}
                except json.JSONDecodeError:
                    return {"success": False, "message": "Invalid IoT parameters"}
                return await self.iot.light_set(
                    action.target,
                    brightness=params.get("brightness"),
                    color=params.get("color"),
                )
            case ActionType.IOT_PARTY_START:
                if not settings.iot_enabled:
                    return {"success": False, "message": "IoT is disabled"}
                return await self.iot.party_start()
            case ActionType.IOT_PARTY_STOP:
                if not settings.iot_enabled:
                    return {"success": False, "message": "IoT is disabled"}
                return await self.iot.party_stop()

            case _:
                return {"success": False, "message": f"Unknown action type: {action.type}"}

    async def _detect_active_browser(self):
        """After opening a URL, detect which browser is now active.

        Waits briefly for the browser to launch, then checks Safari first
        (since AppleScript detection is instant), then falls back to Chrome relay.
        """
        await asyncio.sleep(1.0)
        if await self.safari.is_connected():
            logger.info("Detected Safari as active browser after URL open")
            self._active_browser = "Safari"
        elif await self.browser.is_connected():
            logger.info("Detected Chrome as active browser after URL open")
            self._active_browser = "Google Chrome"
        else:
            logger.info("No browser detected after URL open, defaulting to Safari")
            self._active_browser = "Safari"

    def _get_browser_executor(self) -> BrowserExecutor | SafariExecutor:
        """Pick the right browser executor based on the active app."""
        if self._active_browser in SAFARI_APPS:
            return self.safari
        return self.browser

    async def get_page_snapshot(self, frontmost_app: str = "") -> dict | None:
        """Get a DOM snapshot from the active browser, if connected."""
        if frontmost_app in SAFARI_APPS:
            browser = self.safari
        elif frontmost_app in BROWSER_APPS:
            browser = self.browser
        elif self._active_browser:
            browser = self._get_browser_executor()
        else:
            if await self.safari.is_connected():
                browser = self.safari
            else:
                browser = self.browser
        if not await browser.is_connected():
            return None
        result = await browser.get_snapshot()
        return result if result.get("success") else None

    async def smart_click(
        self,
        target: str,
        app: str | None = None,
        is_browser: bool = False,
        coordinates: tuple[int, int] | None = None,
    ) -> dict:
        """Unified click with strategy cascade: Browser DOM -> Peekaboo AX -> coords -> Vision.

        Called internally when a primary click strategy fails and by the
        verifier when retrying a failed action.
        """
        if is_browser:
            result = await self._get_browser_executor().click(target)
            if result.get("success"):
                return result
            logger.info("smart_click: browser DOM failed for '%s'", target)

        if await self.peekaboo.is_available():
            result = await self.peekaboo.click_element(target, app)
            if result.get("success"):
                return result
            logger.info("smart_click: Peekaboo AX failed for '%s'", target)

        if coordinates and await self.peekaboo.is_available():
            x, y = coordinates
            result = await self.peekaboo.click_at(x, y, app)
            if result.get("success"):
                return result
            logger.info("smart_click: Peekaboo coords failed at (%d,%d)", x, y)

        if coordinates:
            return await self.vision.click_at(coordinates[0], coordinates[1])

        return {"success": False, "message": f"All click strategies exhausted for: {target}"}

    def detect_executor_type(self, app_name: str) -> str:
        """Determine the best executor for a given app."""
        if app_name in BROWSER_APPS:
            return "browser"
        return "accessibility"
