"""
Pydantic request/response models for the OMNI-FT API.
"""

from pydantic import BaseModel
from typing import Optional
from enum import Enum


# ---------------------------------------------------------------------------
# Request Models
# ---------------------------------------------------------------------------

class OrchestrateRequest(BaseModel):
    """Main command request from the Mac app."""
    transcript: str
    frontmost_app: str
    screen_context: Optional[str] = None
    screenshot_b64: Optional[str] = None
    input_source: Optional[str] = None  # canonical tag, see core.input_sources


class MemoryUpdateRequest(BaseModel):
    """Manual memory update."""
    content: str
    section: str = "Preferences"


# ---------------------------------------------------------------------------
# Response Models
# ---------------------------------------------------------------------------

class ActionResult(BaseModel):
    """Result of a single executed action."""
    action_type: str
    target: Optional[str] = None
    success: bool
    message: str
    verified: Optional[bool] = None
    verification_details: Optional[str] = None


class OrchestrateResponse(BaseModel):
    """Full response from the /orchestrate/ endpoint."""
    transcript: str
    actions_planned: int
    actions_executed: int
    success: bool
    message: str
    results: list[ActionResult]
    memories_recalled: int
    execution_id: Optional[int] = None


class MemoryResponse(BaseModel):
    """Response from the /memory/ endpoint."""
    memory_content: str
    today_session: Optional[str]
    total_sessions: int


class HealthResponse(BaseModel):
    """Response from the /health endpoint."""
    status: str
    version: str
    workspace_exists: bool
    memory_file_exists: bool
    browser_connected: bool
    peekaboo_available: bool


# ---------------------------------------------------------------------------
# Internal Action Models
# ---------------------------------------------------------------------------

class ActionType(str, Enum):
    """All supported action types."""
    SYSTEM_OPEN = "system_open"
    SYSTEM_OPEN_URL = "system_open_url"
    SYSTEM_TYPE = "system_type"
    SYSTEM_KEY = "system_key"
    SYSTEM_SWITCH = "system_switch"
    BROWSER_NAVIGATE = "browser_navigate"
    BROWSER_CLICK = "browser_click"
    BROWSER_FILL = "browser_fill"
    BROWSER_SNAPSHOT = "browser_snapshot"
    BROWSER_WAIT = "browser_wait"
    AX_CLICK = "ax_click"
    AX_FOCUS = "ax_focus"
    AX_READ = "ax_read"
    VISION_CLICK = "vision_click"
    VISION_ANALYZE = "vision_analyze"
    IOT_LIGHT_ON = "iot_light_on"
    IOT_LIGHT_OFF = "iot_light_off"
    IOT_LIGHT_SET = "iot_light_set"
    IOT_PARTY_START = "iot_party_start"
    IOT_PARTY_STOP = "iot_party_stop"


class PlannedAction(BaseModel):
    """A single action in the orchestrator's plan."""
    type: ActionType
    target: Optional[str] = None
    value: Optional[str] = None
    app: Optional[str] = None
    description: str
    modifiers: Optional[list[str]] = None
    wait_seconds: Optional[float] = None
