# REFACTOR PLAN — OMNI-FT Codebase Health Check

**Date:** 2026-03-07
**Scope:** Python backend (4,599 lines / 31 files), Swift Mac app (4,131 lines / 25 files), dashboard, data pipeline, eval, scripts
**Goal:** Production-grade code quality without breaking existing functionality

---

## Executive Summary

The codebase is well-structured for a hackathon project with clear separation of concerns. The main problems are architectural: god files that do too many things, duplicate instantiation patterns, dead code from iterative development, and hardcoded values. No circular dependencies were found. The refactor focuses on the Python backend (highest ROI) with targeted fixes for Swift and supporting files.

---

## Phase 1 Audit Findings

### 1. God Files (>300 lines, multiple responsibilities)

| File | Lines | Responsibilities | Severity |
|------|-------|-----------------|----------|
| `backend/services/orchestra/orchestrator.py` | 820 | System prompt, 3 model providers, action parsing, conversation management, memory ops, text generation, observation wrapping | CRITICAL |
| `backend/services/executor/safari_executor.py` | 517 | Navigation, clicking, filling, DOM snapshots, AppleScript runner, JS injection, selector normalization | HIGH |
| `mac-app/.../AppDelegate.swift` | 577 | App lifecycle, 11 service instances, hotkey handling, command routing, BLE pipeline, TTS, backend monitoring | CRITICAL |
| `mac-app/.../AgentWebSocket.swift` | 556 | WS transport, message dispatch, observation capture, user dialogs, heartbeat, reconnection | HIGH |
| `backend/services/memory/memory_search.py` | 337 | Chunking, indexing, hybrid search, FTS5 search, query preparation | MODERATE |
| `backend/routes/ws_agent.py` | 305 | WebSocket lifecycle, state machine, task runner, callbacks | MODERATE |
| `backend/services/executor/peekaboo_executor.py` | 301 | 12 CLI commands, sanitization, availability caching, JSON parsing | MODERATE |
| `backend/services/executor/router.py` | 296 | Action routing, browser detection, smart click, plan execution, verification | MODERATE |

### 2. Duplicate Code

| What | Where | Impact |
|------|-------|--------|


| `Orchestrator()` + `ExecutorRouter()` instantiated twice | `routes/orchestrate.py` lines 25-26, `routes/ws_agent.py` lines 28-29 | Separate instances with potentially inconsistent state |
| `_normalize_selector()` function | `browser_executor.py` line 12, `safari_executor.py` line 16 | Identical implementation in both files |
| `OMNI_SIGNATURE` constant | `browser_executor.py` line 21, `safari_executor.py` line 20 | Same string defined twice |
| `CHAR_TYPE_DELAY_S` timing | `browser_executor.py` line 18, `safari_executor.py` line 19 | Same value (0.03) in both |
| `PeekabooExecutor` + `ScreenAnalyzer` instances | Swift `AppDelegate` + `AgentWebSocket` | WebSocket creates its own copies instead of using injected ones |
| `API` constant + `get()` fetch wrapper + `renderStatus()` | `dashboard/js/app.js` + `dashboard/js/memory-graph.js` | Identical code in both page scripts |
| `_extract_memories()` background task | `routes/orchestrate.py` line 140 | Dead duplicate of orchestrator's own memory_store handling |

### 3. Dead Code

| Code | Location | Evidence |
|------|----------|----------|
| `_extract_memories()` function | `routes/orchestrate.py:140` | Orchestrator handles memory_store directly in agentic loop |
| `MemoryExtractor.extract_and_store()` | `services/memory/memory_extractor.py:34` | No-op method, just logs debug |
| `ALLOWED_ACTIONS` frozenset | `services/memory/memory_extractor.py:24` | Defined but never referenced |
| `VisionExecutor.analyze_screen()` | `services/executor/vision_executor.py:31` | Stub returning empty list `[]` |
| `LocalExecutor` service | `mac-app/.../Services/LocalExecutor.swift` | Imported in AppDelegate but never called in any routing path |
| `chrome-extension/` directory | `backend/chrome-extension/` | No integration point in backend routes or documentation |
| `train_single_turn_backup.jsonl` | `data/` | Old backup files (git handles versioning) |
| `val_single_turn_backup.jsonl` | `data/` | Old backup files |

### 4. Hardcoded Values That Should Be Config

| Value | Location | Should Be |
|------|----------|-----------|
| `/tmp/omnift_screenshot.png` | `vision_executor.py:20` | `config.SCREENSHOT_PATH` |
| `OMNI_SIGNATURE` string | `browser_executor.py:21`, `safari_executor.py:20` | `config.OMNI_SIGNATURE` |
| Sleep times (0.5s, 1.0s) | `snapshot_helpers.py:193,202` | `config.POST_ACTION_DELAY_*` |
| Content path patterns (YouTube, etc.) | `snapshot_helpers.py:63` | Constants module |
| Character type delay (0.03s) | `browser_executor.py:18`, `safari_executor.py:19` | `config.CHAR_TYPE_DELAY` |
| W&B project name `"huggingface"` | `eval/eval_compare.py:36` | `.env` or CLI arg |
| HF endpoint URL | `eval/eval_compare.py:41` | `.env` or CLI arg |
| `kBackendPort = 8000` | `BackendProcessManager.swift` | `Constants.swift` |
| AX snapshot truncation (8000 chars) | `PeekabooExecutor.swift:393` | `Constants.swift` |
| JPEG compression (0.7) | `ScreenAnalyzer.swift` | `Constants.swift` |

### 5. Inconsistent Patterns

| Pattern | Files Using It | Better Approach |
|---------|---------------|-----------------|
| Module-level singleton instances | `health.py` (SafariExecutor, PeekabooExecutor), `orchestrate.py`, `ws_agent.py` | Dependency injection or shared module |
| Callback closures vs async/await | `AgentWebSocket.swift` uses callbacks; rest of Swift uses async/await | Standardize on async/await |
| Error display | Some services show overlay errors, others just log | Consistent error presentation |
| `_normalize_selector()` as free function vs method | `browser_executor.py` (free), `safari_executor.py` (free) | Shared utility |

### 6. Misplaced Files

| File | Current Location | Better Location |
|------|-----------------|-----------------|
| `snapshot_helpers.py` | `routes/` | `core/` or `services/snapshots/` (it's business logic, not a route) |
| `memory_extractor.py` | `services/memory/` | Dead code — remove entirely |

### 7. Missing Error Handling

| Location | Issue |
|----------|-------|
| `vision_executor.py:42-56` | cliclick FileNotFoundError caught, osascript fallback catches all exceptions silently |
| `system_executor.py:122` | `get_frontmost_app()` catches ALL exceptions, returns "Unknown" |
| `relay.py:39` | Non-JSON WebSocket messages get warning but no proper error response |

### 8. Security Issues (Swift — out of refactor scope but noted)

| Issue | Location |
|-------|----------|
| Real API keys committed in source | `mac-app/OMNIFT/Secrets.swift` |

---

## Phase 2: Refactor Execution Plan

### Step 1: Extract Provider Abstraction from Orchestrator (HIGH IMPACT)

**Current:** `orchestrator.py` has `_call_ollama()`, `_call_hf()`, `_call_mistral()` — 3 providers inline (200+ lines).

**Target:**
```
backend/providers/
    __init__.py
    base.py          — Abstract ModelProvider protocol
    mistral.py       — Mistral API provider
    hf_endpoint.py   — HuggingFace Inference Endpoint provider
    ollama.py        — Ollama local provider
    proxy.py         — Supabase proxy (wraps HF provider with proxy URL)
```

Each provider implements:
```python
class ModelProvider(Protocol):
    async def call(self, messages: list[dict], auth_token: str | None = None) -> dict: ...
```

Orchestrator gets `self.provider = get_provider(settings)` — single dispatch point.

**Lines saved from orchestrator.py:** ~200

---

### Step 2: Extract Action Parser from Orchestrator (HIGH IMPACT)

**Current:** `_ACTION_MAP` dict (21 entries) + `_parse_response()` + `_action_signature()` inline in orchestrator.py.

**Target:**
```
backend/core/
    __init__.py
    action_parser.py   — ACTION_MAP, parse_response(), action_signature()
    prompt_builder.py  — COMPACT_SYSTEM_PROMPT, build_system_message()
```

**Lines saved from orchestrator.py:** ~150

---

### Step 3: Extract Shared Browser Utilities (MEDIUM IMPACT)

**Current:** `browser_executor.py` and `safari_executor.py` duplicate `_normalize_selector()`, `OMNI_SIGNATURE`, `CHAR_TYPE_DELAY_S`.

**Target:**
```
backend/services/executor/
    _browser_common.py  — normalize_selector(), OMNI_SIGNATURE, CHAR_TYPE_DELAY_S
```

Both executors import from `_browser_common.py`.

---

### Step 4: Unify Service Instantiation (HIGH IMPACT)

**Current:** `orchestrate.py` and `ws_agent.py` each create their own `Orchestrator()` and `ExecutorRouter()`.

**Target:** Create `backend/core/dependencies.py`:
```python
from functools import lru_cache

@lru_cache
def get_orchestrator() -> Orchestrator:
    return Orchestrator()

@lru_cache
def get_executor_router() -> ExecutorRouter:
    return ExecutorRouter()
```

Both routes import from `dependencies.py`. Health route too.

---

### Step 5: Move snapshot_helpers to core/ (LOW IMPACT)

**Current:** `routes/snapshot_helpers.py` — business logic living in the routes layer.

**Target:** `backend/core/snapshot_helpers.py` — same file, just moved. Update imports in `orchestrate.py` and `ws_agent.py`.

---

### Step 6: Remove Dead Code (LOW IMPACT, HIGH CLEANLINESS)

Delete:
- `routes/orchestrate.py` → `_extract_memories()` function
- `services/memory/memory_extractor.py` → `extract_and_store()` body (keep class for `add_to_section` which IS used)
- `services/memory/memory_extractor.py` → `ALLOWED_ACTIONS` constant
- `services/executor/vision_executor.py` → `analyze_screen()` stub (add `# TODO: implement vision analysis` comment)

---

### Step 7: Extract Hardcoded Values to Constants (LOW IMPACT)

Create `backend/core/constants.py`:
```python
# Timing
POST_ACTION_DELAY_SYSTEM = 0.5
POST_ACTION_DELAY_NAVIGATION = 1.0
CHAR_TYPE_DELAY = 0.03

# Limits
MAX_SNAPSHOT_CHARS = 2000
MAX_OBSERVATION_CHARS = 6000
MAX_CONVERSATION_PAIRS = 6

# Browser
OMNI_SIGNATURE = "\n\nSent with OMNI"

# Vision
SCREENSHOT_TEMP_PATH = "/tmp/omnift_screenshot.png"
```

Move existing magic numbers to reference these constants.

---

### Step 8: Add Type Hints and Docstrings (QUALITY)

For every public function in:
- `core/` (new files — add from scratch)
- `providers/` (new files — add from scratch)
- `services/executor/router.py` (existing — add to public methods)
- `services/memory/memory_search.py` (existing — add to public methods)
- `routes/` (existing — add to endpoint functions)

---

### Step 9: Dashboard JS Deduplication (LOW IMPACT)

Extract shared code to `dashboard/js/shared.js`:
```javascript
const API = window.location.origin;
async function get(path) { ... }
async function renderStatus() { ... }
```

Include in both `index.html` and `memory.html` before page-specific scripts.

---

## Phase 3: What We Will NOT Touch

Per instructions:
- `supabase/` — deployed and working
- `scripts/bundle_backend.sh` — unless path changes require it
- `scripts/build_dmg.sh` — unless path changes require it
- `mac-app/` Swift code — noted issues but not in scope for this refactor (separate PR)
- `data/`, `training/`, `eval/` — working pipeline, don't risk breaking training data
- `build/` directory — generated artifacts
- `chrome-extension/` — mark as deprecated, don't delete (user may have plans)

---

## Target Backend Structure (After Refactor)

```
backend/
    main.py                              — FastAPI app entry point (unchanged)
    config.py                            — Environment settings (unchanged)
    utils.py                             — strip_code_fences, sanitize_applescript (unchanged)
    core/                                — NEW: Business logic layer
        __init__.py
        action_parser.py                 — ACTION_MAP, parse_response(), action_signature()
        prompt_builder.py                — COMPACT_SYSTEM_PROMPT, build_system_message()
        snapshot_helpers.py              — MOVED from routes/
        constants.py                     — All magic numbers and strings
        dependencies.py                  — Singleton orchestrator, executor_router, etc.
    providers/                           — NEW: LLM provider abstraction
        __init__.py
        base.py                          — ModelProvider protocol
        mistral.py                       — Mistral API
        hf_endpoint.py                   — HuggingFace vLLM
        ollama.py                        — Ollama local
        proxy.py                         — Supabase proxy wrapper
    models/                              — Pydantic models (unchanged)
        __init__.py
        database.py
        schemas.py
    routes/                              — API routes (thinned)
        __init__.py
        health.py                        — Uses dependencies.py
        memory.py                        — Unchanged
        orchestrate.py                   — Uses dependencies.py, thinner
        relay.py                         — Unchanged
        ws_agent.py                      — Uses dependencies.py, thinner
    services/
        executor/                        — Executors (minor changes)
            __init__.py
            _browser_common.py           — NEW: shared browser utilities
            browser_executor.py          — Imports from _browser_common
            safari_executor.py           — Imports from _browser_common
            peekaboo_executor.py         — Unchanged
            router.py                    — Unchanged
            system_executor.py           — Unchanged
            verification.py              — Unchanged
            vision_executor.py           — Dead stub removed
        memory/                          — Memory system (minor cleanup)
            __init__.py
            embeddings.py                — Unchanged
            memory_extractor.py          — Dead code removed
            memory_files.py              — Unchanged
            memory_search.py             — Unchanged
        orchestra/                       — Orchestrator (significantly thinned)
            __init__.py
            context_builder.py           — Unchanged
            orchestrator.py              — ~400 lines (down from 820)
        relay/                           — Chrome Extension relay (unchanged)
            __init__.py
            relay_manager.py
```

---

## Execution Order

Each step is one commit. Run backend after each to verify no breakage.

1. **Create `core/constants.py`** — extract magic numbers (no behavior change)
2. **Create `providers/` package** — extract model providers from orchestrator
3. **Create `core/action_parser.py`** — extract action map + parsing from orchestrator
4. **Create `core/prompt_builder.py`** — extract system prompt from orchestrator
5. **Create `core/dependencies.py`** — unify service instantiation
6. **Move `snapshot_helpers.py`** → `core/snapshot_helpers.py`
7. **Create `services/executor/_browser_common.py`** — deduplicate browser utils
8. **Remove dead code** — _extract_memories, analyze_screen stub, ALLOWED_ACTIONS
9. **Create `dashboard/js/shared.js`** — deduplicate dashboard JS
10. **Add type hints + docstrings** — all public APIs in new files
11. **Update README.md** — reflect new structure

---

## Metrics (Expected)

| Metric | Before | After |
|--------|--------|-------|
| orchestrator.py lines | 820 | ~400 |
| Duplicate Orchestrator instances | 2 | 1 (singleton) |
| Duplicate browser code | 2 files | shared module |
| Dead code functions | 5 | 0 |
| Files with hardcoded magic numbers | 8+ | 1 (constants.py) |
| Provider switching complexity | match/case in orchestrator | Provider protocol + factory |
| New files created | — | 8 (core/ + providers/) |
| Files deleted | — | 0 (only code removed from existing) |
