"""
Post-action verification system.

Cheap-first cascade:
  Tier 1: AX tree diff (free -- via peekaboo see)
  Tier 2: DOM diff (free -- via browser snapshot, browser only)
"""

import logging
from dataclasses import dataclass, field

logger = logging.getLogger("omnift.executor.verification")

AX_ELEMENT_COUNT_THRESHOLD = 3
AX_INTERACTABLE_THRESHOLD = 1
AX_NEW_ELEMENT_THRESHOLD = 5
AX_HIGH_CONFIDENCE_THRESHOLD = 5
DOM_ELEMENT_COUNT_THRESHOLD = 3


@dataclass
class BeforeState:
    """Snapshot captured before an action for later comparison."""

    ax_elements: list[dict] = field(default_factory=list)
    ax_element_count: int = 0
    ax_interactable_count: int = 0
    ax_snapshot_id: str | None = None
    dom_snapshot: list[dict] | None = None
    dom_url: str | None = None
    dom_title: str | None = None


@dataclass
class VerificationResult:
    """Outcome of post-action verification."""

    verified: bool
    tier_used: str  # "ax_diff", "dom_diff", "skipped"
    confidence: str  # "high", "medium", "low"
    details: str
    changes: list[str] = field(default_factory=list)
    after_state: BeforeState | None = None


class ActionVerifier:
    """Tiered post-action verification: AX diff -> DOM diff."""

    def __init__(self, peekaboo, browser_executor):
        self._peekaboo = peekaboo
        self._browser = browser_executor

    async def capture_before_state(
        self, app: str | None = None, is_browser: bool = False
    ) -> BeforeState | None:
        """Capture AX tree (and DOM snapshot if browser) before an action."""
        state = BeforeState()

        if await self._peekaboo.is_available():
            result = await self._peekaboo.see(app)
            if result.get("success") and result.get("data"):
                data = result["data"]
                state.ax_elements = data.get("ui_elements", [])
                state.ax_element_count = data.get("element_count", len(state.ax_elements))
                state.ax_interactable_count = data.get("interactable_count", 0)
                state.ax_snapshot_id = data.get("snapshot_id")
            elif result.get("permission_error"):
                logger.debug("Peekaboo see failed (permission), skipping AX capture")
                return None

        if is_browser and self._browser:
            try:
                if await self._browser.is_connected():
                    dom_result = await self._browser.get_snapshot()
                    if dom_result.get("success"):
                        state.dom_snapshot = dom_result.get("snapshot", [])
                        state.dom_url = dom_result.get("url")
                        state.dom_title = dom_result.get("title")
            except Exception as e:
                logger.debug("DOM snapshot failed (non-critical): %s", e)

        return state

    async def verify_action(
        self,
        before: BeforeState,
        action_description: str,
        app: str | None = None,
        is_browser: bool = False,
        verification_level: str = "cheap",
    ) -> VerificationResult:
        """Run tiered verification after an action."""
        after = BeforeState()

        if await self._peekaboo.is_available():
            result = await self._peekaboo.see(app)
            if result.get("success") and result.get("data"):
                data = result["data"]
                after.ax_elements = data.get("ui_elements", [])
                after.ax_element_count = data.get("element_count", len(after.ax_elements))
                after.ax_interactable_count = data.get("interactable_count", 0)
                after.ax_snapshot_id = data.get("snapshot_id")

        ax_result = self._ax_diff(before, after)
        if ax_result.verified:
            ax_result.after_state = after
            return ax_result

        if is_browser and self._browser:
            dom_result = await self._dom_diff(before, after, app)
            if dom_result.verified:
                dom_result.after_state = after
                return dom_result

        return VerificationResult(
            verified=False,
            tier_used="ax_diff",
            confidence="low",
            details="No UI changes detected after action",
            after_state=after,
        )

    # ------------------------------------------------------------------
    # Tier 1: AX tree diff
    # ------------------------------------------------------------------

    def _ax_diff(self, before: BeforeState, after: BeforeState) -> VerificationResult:
        """Compare AX tree before/after. Check element counts, roles, enabled states."""
        changes = []

        count_delta = abs(after.ax_element_count - before.ax_element_count)
        if count_delta >= AX_ELEMENT_COUNT_THRESHOLD:
            changes.append(f"Element count changed by {count_delta} ({before.ax_element_count} -> {after.ax_element_count})")

        inter_delta = abs(after.ax_interactable_count - before.ax_interactable_count)
        if inter_delta >= AX_INTERACTABLE_THRESHOLD:
            changes.append(f"Interactable count changed by {inter_delta}")

        before_roles = {(el.get("role"), el.get("title")) for el in before.ax_elements}
        after_roles = {(el.get("role"), el.get("title")) for el in after.ax_elements}
        new_elements = after_roles - before_roles
        alert_roles = {"AXDialog", "AXSheet", "AXAlert", "dialog", "sheet", "alert"}
        new_alerts = [r for r in new_elements if r[0] in alert_roles]
        if new_alerts:
            changes.append(f"New dialog/alert appeared: {new_alerts[0][1] or new_alerts[0][0]}")

        new_count = len(after_roles - before_roles)
        removed_count = len(before_roles - after_roles)
        if new_count >= AX_NEW_ELEMENT_THRESHOLD:
            changes.append(f"{new_count} new elements appeared")
        if removed_count >= AX_NEW_ELEMENT_THRESHOLD:
            changes.append(f"{removed_count} elements disappeared")

        if changes:
            confidence = "high" if count_delta >= AX_HIGH_CONFIDENCE_THRESHOLD or new_alerts else "medium"
            return VerificationResult(
                verified=True,
                tier_used="ax_diff",
                confidence=confidence,
                details="; ".join(changes),
                changes=changes,
            )

        return VerificationResult(
            verified=False,
            tier_used="ax_diff",
            confidence="low",
            details="No significant AX tree changes",
        )

    # ------------------------------------------------------------------
    # Tier 2: DOM diff (browser only)
    # ------------------------------------------------------------------

    async def _dom_diff(
        self, before: BeforeState, after: BeforeState, app: str | None
    ) -> VerificationResult:
        """Compare DOM snapshots before/after."""
        changes = []

        after_dom_url = None
        after_dom_title = None
        after_dom_snapshot = None
        try:
            if await self._browser.is_connected():
                dom_result = await self._browser.get_snapshot()
                if dom_result.get("success"):
                    after_dom_url = dom_result.get("url")
                    after_dom_title = dom_result.get("title")
                    after_dom_snapshot = dom_result.get("snapshot", [])
        except Exception as e:
            logger.debug("DOM snapshot failed during verification: %s", e)

        if before.dom_url and after_dom_url and before.dom_url != after_dom_url:
            changes.append(f"URL changed: {before.dom_url[:60]} -> {after_dom_url[:60]}")

        if before.dom_title and after_dom_title and before.dom_title != after_dom_title:
            changes.append(f"Title changed: {before.dom_title[:40]} -> {after_dom_title[:40]}")

        if before.dom_snapshot is not None and after_dom_snapshot is not None:
            before_count = len(before.dom_snapshot)
            after_count = len(after_dom_snapshot)
            delta = abs(after_count - before_count)
            if delta >= DOM_ELEMENT_COUNT_THRESHOLD:
                changes.append(f"DOM elements changed by {delta}")

        if changes:
            confidence = "high" if any("URL changed" in c for c in changes) else "medium"
            return VerificationResult(
                verified=True,
                tier_used="dom_diff",
                confidence=confidence,
                details="; ".join(changes),
                changes=changes,
            )

        return VerificationResult(
            verified=False,
            tier_used="dom_diff",
            confidence="low",
            details="No significant DOM changes",
        )
