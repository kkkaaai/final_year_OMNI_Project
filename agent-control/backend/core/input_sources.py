"""Canonical string constants for the `input_source` field.

This field tags which client a transcript came from so the orchestrator /
prompt can behave slightly differently per source (e.g. phrasing hints,
context enrichment choices). Kept as plain strings — no registry / plugin
machinery — so new sources are a one-line add.
"""

# Mac menu-bar app
MAC_FN_KEY        = "mac_fn_key"         # Fn push-to-talk voice capture
MAC_PEBBLE_PILL   = "mac_pebble_pill"    # the in-app text pill

# External pebble hardware (this repo's `hardware/` product)
PEBBLE_HW_USB     = "pebble_hw_usb"      # USB-CDC serial
PEBBLE_HW_BLE     = "pebble_hw_ble"      # BLE (available once battery lands)

# Operational clients
CLI               = "cli"                # curl / scripts / tests

ALL = {
    MAC_FN_KEY, MAC_PEBBLE_PILL,
    PEBBLE_HW_USB, PEBBLE_HW_BLE,
    CLI,
}


def is_pebble_hw(source: str | None) -> bool:
    return source in (PEBBLE_HW_USB, PEBBLE_HW_BLE)


def normalize(source: str | None) -> str | None:
    """Return `source` only if it's a known canonical value, else None.

    Clients control the `input_source` field and it gets interpolated into the
    LLM's screen_context, so unknown values must not pass through — otherwise
    a malicious client could smuggle prompt-injection payloads via this tag.
    """
    if source is None:
        return None
    return source if source in ALL else None


def prefix_screen_context(base: str | None, source: str | None) -> str:
    """Prepend a normalized `[input_source: …]` line to a screen_context string.

    Extracted so /orchestrate and /ws/agent handle this identically.
    """
    normalized = normalize(source)
    tag = f"[input_source: {normalized}]" if normalized else ""
    base = base or ""
    if tag and base:
        return f"{tag}\n{base}"
    return tag or base
