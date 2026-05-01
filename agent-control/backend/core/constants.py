"""Shared constants for the OMNI-FT backend.

Centralizes magic numbers and strings that were previously scattered
across orchestrator, executors, and snapshot helpers.
"""

# --- Orchestrator limits ---

MAX_ACTION_FIELD_LENGTH = 3000
MAX_OBSERVATION_CHARS = 6000
MAX_CONVERSATION_PAIRS = 6
MAX_BLOCKED_REPEATS = 3
MAX_CONSECUTIVE_OBSERVES = 2
MAX_CONSECUTIVE_ERRORS = 10   # Tolerates transient failures (network, parsing) before giving up
MAX_ABSOLUTE_TURNS = 50       # Safety cap to prevent infinite loops

# --- Snapshot limits ---

MAX_SNAPSHOT_CHARS = 8000
MAX_INPUT_ELEMENTS = 1000

# --- Browser executor shared constants ---

OMNI_SIGNATURE = "\n\n-- written, created, and saved by OMNI"
SIGNATURE_MIN_LENGTH = 30
CHAR_TYPE_DELAY_MS = 30
CHAR_TYPE_DELAY_S = 0.03
PER_CHAR_TIMEOUT_S = 0.05
MIN_TYPE_TIMEOUT_S = 15.0

# --- Post-action observation delays ---

POST_ACTION_DELAY_SYSTEM = 0.5
POST_ACTION_DELAY_NAVIGATION = 1.0
POST_ACTION_DELAY_INTERACTION = 0.5

# --- Memory sections ---

ALLOWED_MEMORY_SECTIONS = frozenset({
    "About the User",
    "Preferences",
    "Work",
    "Apps & Shortcuts",
    "Relationships",
})

# --- Mistral API ---

MISTRAL_API_URL = "https://api.mistral.ai/v1/chat/completions"

# --- Anthropic (Claude) API ---

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_API_VERSION = "2023-06-01"

# --- Actions exempt from repeated-action detection ---

NON_EXECUTABLE_ACTIONS = frozenset({
    "done", "ask_user", "observe_only", "memory_search",
    "memory_store", "generate_text", "wait_for", "conversation",
})

# --- Vision ---

SCREENSHOT_TEMP_PATH = "/tmp/omnift_screenshot.png"

# --- WebSocket input limits ---

MAX_SCREENSHOT_B64_LEN = 200_000
MAX_BROWSER_URL_LEN = 2000
