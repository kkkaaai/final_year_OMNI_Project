# OMNI Product Map

**Generated**: 2026-03-13 from actual source code audit (117 files, ~19,800 lines)
**Purpose**: Complete technical reference. A developer who has never seen this codebase can read this and rebuild it.

---

## 1. System Overview

OMNI is a voice-controlled Mac automation agent. The user speaks a command, and OMNI executes it on their computer through a multi-turn agentic loop: plan an action, execute it, observe the result, decide the next action, repeat until done.

### Request Lifecycle

```
1a. User presses Fn key (voice input)
    → HotkeyManager.swift (CGEvent tap on Fn keyDown)
    → AppDelegate.handleFnPress()

1b. User clicks Pebble and types (text input)
    → PebbleWindowController.activateInput() → KeyablePanel becomes key
    → User types command, hits Return
    → PebbleWindowController.onSubmit → AppDelegate.routeCommand()
    → Skips steps 2-3, goes directly to step 4

2. Audio recording starts
   → AudioRecorder.start() → AAC 16kHz mono to temp file

3. User releases Fn key
   → AudioRecorder.stop() → returns file URL
   → WhisperClient.transcribe(fileURL)
     Two modes:
       a) Supabase proxy: POST {supabaseURL}/functions/v1/whisper (with JWT)
       b) Direct OpenAI: POST api.openai.com/v1/audio/transcriptions

4. Transcription routed to backend
   → AppDelegate.routeCommand(transcript, activeApp, browserURL, screenshot)
     Priority: WebSocket first → HTTP fallback → show error

   WebSocket path:
     → AgentWebSocket.startTask(transcript, activeApp, browserURL, screenshot)
     → ws://localhost:8000/ws/agent
     → ws_agent.py: _run_task()

   HTTP path:
     → BackendClient.orchestrateV2()
     → POST http://localhost:8000/orchestrate/
     → orchestrate.py: orchestrate()

5. Backend enriches context
   → orchestrate.py: memory_search.index_all()
   → get_page_snapshot() if user is in a browser
   → orchestrator.run(transcript, frontmostApp, executeFn, screenContext, observeFn)

6. Orchestrator builds system prompt
   → context_builder.build(transcript, frontmostApp, screenContext)
   → Assembles: identity + user profile + memories + session + commands + skills + guidelines + screen state
   → Prepends COMPACT_SYSTEM_PROMPT (22 action types incl. conversation, strategies, output format)

7. Model call
   → providers/registry.py: get_provider() → MistralProvider | HFEndpointProvider | OllamaProvider
   → Production: MistralProvider → POST https://api.mistral.ai/v1/chat/completions
   → Proxy mode: HFEndpointProvider → POST {proxy_base_url}/chat-completions (with auth token)
   → Returns: {"thought": "...", "action_type": "...", "parameters": {...}}

8. Action execution
   → _ACTION_MAP[action_type](parameters) → PlannedAction
   → ExecutorRouter.execute_single(action) dispatches to:
     system_* → SystemExecutor (subprocess, AppleScript)
     browser_* → BrowserExecutor (Chrome Extension CDP) or SafariExecutor (AppleScript+JS)
     ax_* → PeekabooExecutor (macOS Accessibility CLI)
     vision_* → VisionExecutor (screencapture, cliclick)
   → Returns: {"success": bool, "message": str}

9. Post-action observation
   → snapshot_helpers.observe_after(executor_router, action, result)
   → Cascade: DOM snapshot → AX tree snapshot → text-only
   → Wrapped in <page_observation> XML with UNTRUSTED warning
   → Appended to conversation as user message

10. Loop, conversation, or done
    → If action_type == "done": return summary
    → If action_type == "conversation": extract message, optionally store
      learned info to memory, send "conversation" WS message, break loop
    → If turns < max_agent_turns (10): goto step 7
    → Sliding window: keep system + initial user + last 6 turn-pairs

11. Response to Mac app
    WebSocket: step_update messages during loop, conversation or done message at end
    HTTP: single OrchestrateResponse with all results

12. Mac app displays result
    → AppDelegate.displayBackendResult()
    → OverlayWindow shows result with thumbs up/down buttons
    → For conversation: OverlayWindow shows compact reply (no thumbs), 6s dismiss
    → TTS narration via ElevenLabsClient.speak()

13. Conversation context carryover
    → AgentWebSocket stores last exchange (user input + OMNI reply + timestamp)
    → If next task arrives within 60s, prior exchange is prepended to transcript
    → One-shot: consumed after use, not accumulated
```

---

## 2. Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                         User's Mac                                  │
│                                                                     │
│  ┌──────────────────────────────────┐                               │
│  │      OMNIFT.app (Swift 6.0)      │                               │
│  │                                  │                               │
│  │  Fn key ──→ HotkeyManager       │                               │
│  │         ──→ AudioRecorder        │                               │
│  │         ──→ WhisperClient ───────────→ Supabase /whisper proxy   │
│  │                  │               │         (or direct OpenAI)    │
│  │                  ↓               │                               │
│  │         AppDelegate.route()      │                               │
│  │           │            │         │                               │
│  │      WebSocket      HTTP POST    │                               │
│  │           │            │         │                               │
│  │  ┌────────────────────────────┐  │                               │
│  │  │ OverlayWindow (NSPanel)    │  │   ┌───────────────────────┐   │
│  │  │ • listening (pulsing dot)  │  │   │ BLEMicManager         │   │
│  │  │ • processing (spinner)     │  │   │ ESP32-S3 wearable mic │   │
│  │  │ • steps (progress bar)     │  │   │ CoreBluetooth         │   │
│  │  │ • result (thumbs up/down)  │  │   └───────────────────────┘   │
│  │  │ • conversing (compact text)│  │                               │
│  │  │ • askUser (option buttons) │  │   ┌───────────────────────┐   │
│  │  └────────────────────────────┘  │   │ PebbleWindow (NSPanel)│   │
│  │                                  │   │ • Floating pill, dock  │   │
│  │                                  │   │ • Click → text input   │   │
│  │                                  │   │ • Submit → routeCmd()  │   │
│  │                                  │   └───────────────────────┘   │
│  └──────────────────────────────────┘                               │
│         │ WebSocket          │ HTTP                                  │
│         ↓                    ↓                                       │
│  ┌──────────────────────────────────────────────────────┐           │
│  │          Backend (FastAPI, localhost:8000)             │           │
│  │                                                       │           │
│  │  routes/ws_agent.py ←──── routes/orchestrate.py       │           │
│  │         │                        │                    │           │
│  │         └────────┬───────────────┘                    │           │
│  │                  ↓                                    │           │
│  │    services/orchestra/orchestrator.py                  │           │
│  │    ┌─────────────────────────────────┐                │           │
│  │    │ AGENTIC LOOP (max 10 turns)     │                │           │
│  │    │                                 │                │           │
│  │    │  context_builder.build()        │                │           │
│  │    │         ↓                       │                │           │
│  │    │  provider.call(messages)  ──────────→ Mistral API│           │
│  │    │         ↓                       │    (or proxy)  │           │
│  │    │  parse JSON response            │                │           │
│  │    │         ↓                       │                │           │
│  │    │  ExecutorRouter.execute_single()│                │           │
│  │    │    ├─ SystemExecutor            │                │           │
│  │    │    ├─ BrowserExecutor ──→ Chrome Extension (CDP) │           │
│  │    │    ├─ SafariExecutor  (AppleScript + JS)         │           │
│  │    │    ├─ PeekabooExecutor (AX tree CLI)             │           │
│  │    │    └─ VisionExecutor  (screencapture, cliclick)  │           │
│  │    │         ↓                       │                │           │
│  │    │  observe_after() → snapshot     │                │           │
│  │    │         ↓                       │                │           │
│  │    │  if action != "done": loop      │                │           │
│  │    └─────────────────────────────────┘                │           │
│  │                                                       │           │
│  │  services/memory/ ←→ SQLite (FTS5 + sqlite-vec)       │           │
│  │  services/skills/ ←→ SQLite (skills, feedback, logs)  │           │
│  │  dashboard/ (static files at /dashboard/)             │           │
│  └──────────────────────────────────────────────────────┘           │
└─────────────────────────────────────────────────────────────────────┘

                              │
                    (proxy mode only)
                              ↓
              ┌──────────────────────────────┐
              │   Supabase Cloud             │
              │                              │
              │   Auth (email + Apple)        │
              │   /chat-completions proxy ──→ Mistral API
              │   /whisper proxy ──────────→ OpenAI Whisper
              │   /account                   │
              │   Usage metering + credits   │
              └──────────────────────────────┘
```

---

## 3. Backend — Every File

### Entry Point

**`backend/main.py`** (64 lines)
- FastAPI app with CORS (localhost:8000 only)
- Lifespan: creates workspace via MemoryFiles.ensure_workspace()
- Registers 6 routers: health, orchestrate, ws_agent, memory, relay, feedback
- Mounts dashboard static files (dev: `../dashboard/`, bundled: `$OMNI_RESOURCES_DIR/dashboard/`)

### Configuration

**`backend/config.py`** (83 lines)
- `Settings(BaseSettings)`: loads from `.env`
- Key fields: `model_provider` (ollama|mistral|hf), `proxy_enabled` (bool), `proxy_base_url` (validated: HTTPS + *.supabase.co), `max_agent_turns` (10), `orchestrator_max_tokens` (1024), `embedding_model` (text-embedding-3-small), `embedding_dimensions` (512), `peekaboo_timeout` (30s), `relay_timeout` (15s)
- Exports: `settings` singleton

### Core

**`backend/core/constants.py`** (64 lines)
- `MAX_OBSERVATION_CHARS` = 6000
- `MAX_SNAPSHOT_CHARS` = 8000
- `MAX_CONVERSATION_PAIRS` = 6
- `MAX_BLOCKED_REPEATS` = 3
- `MAX_CONSECUTIVE_OBSERVES` = 4
- `MAX_ACTION_FIELD_LENGTH` = 2000
- `ALLOWED_MEMORY_SECTIONS` = ["About the User", "Preferences", "Work", "Apps & Shortcuts", "Relationships"]
- `NON_EXECUTABLE_ACTIONS` = {"done", "memory_search", "memory_store", "generate_text", "ask_user", "wait_for", "observe_only", "conversation"}
- `MISTRAL_API_URL` = "https://api.mistral.ai/v1/chat/completions"
- `OMNI_SIGNATURE` = "OMNI-FT"

**`backend/core/dependencies.py`** (33 lines)
- `@lru_cache(maxsize=1)` singletons: `get_orchestrator()`, `get_executor_router()`, `get_memory_files()`, `get_memory_search()`
- Called by: orchestrate.py, ws_agent.py

**`backend/core/snapshot_helpers.py`** (220 lines)
- `get_page_snapshot(executor_router, frontmost_app)`: gets DOM snapshot from browser executor
- `get_ax_snapshot(executor_router, app_name)`: gets AX tree from Peekaboo
- `observe_after(executor_router, action, result)`: post-action observation with cascade (DOM → AX → text)
- `truncate_snapshot(text, max_chars)`: intelligent truncation preserving interactive elements
- `prioritize_elements(raw_html, max_chars)`: extracts buttons, links, inputs first

### Models

**`backend/models/database.py`** (85 lines)
- `get_db()`: returns sqlite3.Connection with sqlite-vec loaded
- `init_db()`: creates tables: `memory_fts` (FTS5: content, source_file, section, updated_at), `chunk_metadata` (chunk_id, content, content_hash, source_file, section, chunk_index, updated_at), `memory_vec` (vec0: chunk_id PK, embedding float[512] cosine), `index_metadata` (file_path PK, last_indexed_at, file_hash)
- DB path: `{workspace}/search_index.sqlite`

**`backend/models/schemas.py`** (103 lines)
- `OrchestrateRequest`: transcript, frontmost_app, screen_context?, screenshot_b64?
- `OrchestrateResponse`: transcript, actions_planned, actions_executed, success, message, results[], memories_recalled, execution_id?
- `ActionResult`: action_type, target?, success, message, verified?, verification_details?
- `ActionType(Enum)`: 16 executor action types (does NOT include memory/done/ask_user — those are handled inline)
- `PlannedAction`: type, target?, value?, app?, description, modifiers?, wait_seconds?

### Providers

**`backend/providers/base.py`** (17 lines)
- `ModelProvider(Protocol)`: `async call(messages: list[dict], auth_token: str | None) -> dict`

**`backend/providers/_parsing.py`** (113 lines)
- `parse_model_response(raw)`: extracts JSON from model output
- `parse_raw_content(content)`: strips `[TOOL_CALLS]` prefix, code fences, lowercases action_type
- `reformat_for_training(messages)`: converts OpenAI chat format for Ollama

**`backend/providers/registry.py`** (24 lines)
- `get_provider(http_client)`: returns provider based on `settings.model_provider`
  - "mistral" → MistralProvider (or HFEndpointProvider when proxy_enabled)
  - "hf" → HFEndpointProvider
  - "ollama" → OllamaProvider

**`backend/providers/mistral.py`** (39 lines)
- Direct Mistral API call with `response_format={"type": "json_object"}`
- Temperature 0.3, max_tokens from settings

**`backend/providers/hf_endpoint.py`** (49 lines)
- Two modes: direct HF endpoint OR Supabase proxy
- Proxy mode: POST `{proxy_base_url}/chat-completions` with Bearer auth_token
- Direct mode: POST `{hf_endpoint_url}/v1/chat/completions`

**`backend/providers/ollama.py`** (43 lines)
- POST to local Ollama, reformats messages for training format

### Routes

**`backend/routes/orchestrate.py`** (122 lines)
- `POST /orchestrate/`: main command endpoint
- Flow: index_all() → get_page_snapshot() if browser → orchestrator.run() → log session → return response
- Extracts auth token from Authorization header for proxy passthrough

**`backend/routes/ws_agent.py`** (290 lines)
- `WebSocket /ws/agent`: real-time agentic loop
- Protocol messages (server → client): `connected`, `step_update`, `ask_user`, `narration`, `done`, `error`, `heartbeat_ack`
- Protocol messages (client → server): `auth`, `heartbeat`, `start_task`, `cancel_task`, `user_reply`
- Connection-scoped state: cancel_event, user_reply_future
- Callbacks wired to orchestrator: ask_user_fn, step_update_fn, narration_fn

**`backend/routes/health.py`** (31 lines)
- `GET /health`: returns workspace_exists, memory_file_exists, browser_connected, peekaboo_available

**`backend/routes/memory.py`** (81 lines)
- `GET /memory/`: read MEMORY.md content + today's session + total session count
- `GET /memory/search?q=`: hybrid search with limit
- `GET /memory/sessions`: list all session dates
- `GET /memory/sessions/{date}`: read specific session
- `POST /memory/update`: add content to section
- `DELETE /memory/reset`: clear all memory (with path traversal prevention)

**`backend/routes/relay.py`** (46 lines)
- `WebSocket /ws/browser-relay`: Chrome Extension relay bridge
- Registers/unregisters connection on relay_manager singleton

**`backend/routes/feedback.py`** (56 lines)
- `POST /feedback/thumbs-down/{execution_id}`: returns execution summary + 4 failure options
- `POST /feedback/submit/{execution_id}`: processes feedback with immediate signals
- Body: `{"failure_type": "wrong_app"|"wrong_action"|"wrong_content"|"ignored_preference", "skill_name"?: str}`
- Lazy-initialized FeedbackStore via `init_feedback()`

### Orchestrator

**`backend/services/orchestra/orchestrator.py`** (600 lines)

The core agentic loop. Key components:

`COMPACT_SYSTEM_PROMPT` (109 lines): Defines OMNI's identity, all 21 action types with parameter schemas, 9 key strategies, and output format. This exact prompt was used during fine-tuning and must match `data/generate_dataset.py`.

`Orchestrator.__init__()`: Creates ContextBuilder, MemorySearch, MemoryFiles, MemoryExtractor, httpx.AsyncClient, model provider. Optional: ExecutionLog.

`Orchestrator.run()` parameters: transcript, frontmost_app, execute_fn, screen_context, screenshot_b64, observe_fn, max_turns, cancel_event, ask_user_fn, step_update_fn, narration_fn, auth_token.

Loop mechanics:
1. Build context via context_builder.build()
2. Create system message = COMPACT_SYSTEM_PROMPT + context
3. Create user message with `<user_voice_command>` and `<active_app>` XML tags
4. For each turn (max 10):
   a. Check cancel_event
   b. Call model via provider
   c. Parse JSON: thought, action_type, parameters
   d. Track in action_log for execution logging
   e. Handle special actions inline: done, memory_search, memory_store, generate_text, ask_user, wait_for, observe_only
   f. Detect repeated actions: successful signatures skip, failed signatures block (max 3)
   g. Detect observe_only loops (max 4 consecutive)
   h. Build PlannedAction via _ACTION_MAP
   i. Validate field lengths (max 2000 chars)
   j. Execute via execute_fn
   k. Track success/failure signatures
   l. Get observation via observe_fn → wrap in `<page_observation>` XML
   m. Sliding window: keep first 2 messages + last 12 messages
5. Log execution (if ExecutionLog configured)
6. Return (results, memories_recalled, summary, execution_id)

**`backend/services/orchestra/context_builder.py`** (146 lines)
- `ContextBuilder.__init__(skill_store?, profile_manager?)`: optional skills layer dependencies
- `build(transcript, frontmost_app, screen_context)` assembles context in this order:
  1. `## User Identity` — extracted from "About the User" section in MEMORY.md
  2. `## User Profile` — always-loaded from user-profile.md (500 token budget)
  3. `## Relevant Memories` — hybrid_search results (up to 5, each truncated to 1500 chars)
  4. `## Today's Session` — last 2000 chars of today's session log
  5. `## Learned Command Patterns` — last 1000 chars of COMMANDS.md
  6. `## Runtime Guidelines` — hardcoded safety rules (email drafts, browser tabs, ask_user)
  7. `## Relevant Skills` — skill retriever output (2500 token budget, top 2 matches)
  8. `## Current Screen State` — active app + screen context in XML tags

### Executors

**`backend/services/executor/router.py`** (296 lines)
- `ExecutorRouter`: orchestrates all 5 executors
- `execute_single(action)`: match/case on ActionType, dispatches to correct executor
- `execute_plan(actions)`: sequential execution with optional verification
- `smart_click(target, app)`: cascade: PeekabooExecutor.click_element() → Safari/BrowserExecutor.click()
- `_detect_active_browser()`: AppleScript check for Safari/Chrome frontmost
- `BROWSER_APPS` = {"Safari", "Google Chrome", "Chrome", "Chromium", "Arc", "Firefox", "Brave Browser", "Microsoft Edge"}

**`backend/services/executor/system_executor.py`** (124 lines)
- `open_app(name)`: subprocess.run(["open", "-a", name])
- `open_url(url)`: validates URL scheme (http/https/file/mailto only), subprocess.run(["open", url])
- `type_text(text)`: AppleScript `keystroke` (sanitizes for AppleScript strings)
- `press_key(key, modifiers)`: AppleScript `key code` with modifier flags. KEY_CODES dict maps 30+ key names to macOS keycodes.
- `switch_to_app(name)`: AppleScript `activate`
- `get_frontmost_app()`: AppleScript to get frontmost application name

**`backend/services/executor/browser_executor.py`** (133 lines)
- Communicates via RelayManager to Chrome Extension
- `navigate(url)`: send navigate command
- `click(target)`: normalize_selector() then CSS → text → role fallback
- `fill(target, value)`: progressive CDP typing (char by char with 50ms delay) → bulk JS fallback
- `get_snapshot()`: requests AX tree from extension
- `wait(seconds)`: asyncio.sleep

**`backend/services/executor/safari_executor.py`** (500 lines)
- All operations via AppleScript + JavaScript injection
- `navigate(url)`: `set URL of current tab`
- `click(target)`: JS querySelector with CSS → text → role, 2 retry attempts with element re-query
- `fill(target, value)`: detects contentEditable, uses focus + progressive AppleScript keystroke typing (10ms delay between chars), bulk JS fallback
- `get_snapshot()`: JS injection that queries all interactive elements (a, button, input, select, textarea, [role], [onclick]) and formats as text with attributes

**`backend/services/executor/peekaboo_executor.py`** (301 lines)
- Wraps the Peekaboo CLI binary for macOS Accessibility
- `_find_peekaboo()`: checks bundled path first (`OMNI_RESOURCES_DIR/peekaboo`), then system PATH
- `see(app, max_depth)`: AX tree dump, JSON parsed
- `click_element(target, app)`: click by accessibility ID (B1, T2) or fuzzy label match
- `click_at(x, y)`: coordinate click
- `type_text(text)`: type into focused element
- `press_key(key)`: single keystroke
- `hotkey(modifiers, key)`: keyboard shortcut
- `scroll(direction, amount)`: scroll in direction
- `focus_element(target, app)`: focus without clicking
- `read_element(target, app)`: read element value
- Input sanitization: strips shell metacharacters, validates coordinates

**`backend/services/executor/vision_executor.py`** (65 lines)
- Last resort executor
- `take_screenshot()`: subprocess.run(["screencapture", "-x", path])
- `analyze_screen(intent)`: STUB — returns "Vision analysis not yet implemented"
- `click_at(x, y)`: tries cliclick first, falls back to Quartz CGEvent

**`backend/services/executor/_browser_common.py`** (30 lines)
- `normalize_selector(raw)`: strips prefixes: `text=`, `[aria-label="..."]`, `[name="..."]`, `[role="..."]`

**`backend/services/executor/verification.py`** (223 lines)
- `ActionVerifier`: post-action verification
- `capture_before(action)`: stores AX tree or DOM state
- `verify(action, before_state, result)`: compares before/after
- Tier 1 (AX): checks element count change, focus change
- Tier 2 (DOM): checks URL change, title change, element count delta

### Memory

**`backend/services/memory/memory_files.py`** (145 lines)
- File-based storage in `{workspace}/` (default: `~/.omnift/workspace/`)
- `MEMORY_TEMPLATE`: creates MEMORY.md with 5 sections (About the User, Preferences, Work, Apps & Shortcuts, Relationships)
- `ensure_workspace()`: creates directory structure + initial files
- `read_memory()`: reads MEMORY.md
- `read_today_session()`: reads sessions/{YYYY-MM-DD}.md
- `read_commands()`: reads COMMANDS.md
- `append_session(entry)`: appends timestamped entry to today's session

**`backend/services/memory/memory_search.py`** (337 lines)
- Hybrid FTS5 + sqlite-vec search
- Chunking: sliding window, ~400 tokens (1600 chars), 80-token overlap (320 chars), min 40 chars
- `index_file(path)`: hash-based skip for unchanged files, chunks, embeds, stores
- `index_all()`: indexes all .md files in workspace
- `hybrid_search(query, limit)`: FTS5 search + vector search → Reciprocal Rank Fusion (RRF_K=60, 70% vector, 30% keyword)
- Graceful degradation: if embeddings unavailable, FTS5-only

**`backend/services/memory/embeddings.py`** (92 lines)
- `EmbeddingService`: lazy-loaded OpenAI client
- `embed_text(text)`: single embedding via text-embedding-3-small (512 dims)
- `embed_batch(texts, max_batch=100)`: batch embedding
- Returns None if no OPENAI_API_KEY

**`backend/services/memory/memory_extractor.py`** (47 lines)
- `add_to_section(content, section)`: appends to MEMORY.md section
- `_update_in_section(memory, section, content)`: finds section header, inserts before next section

### Relay

**`backend/services/relay/relay_manager.py`** (161 lines)
- Singleton WebSocket bridge to Chrome Extension
- `register(websocket)`: stores active connection
- `send_command(command, params, timeout)`: sends JSON, awaits UUID-correlated response
- `handle_message(data)`: resolves pending futures by message ID
- Default timeout: 15 seconds

### Skills

**`backend/services/skills/models.py`** (31 lines)
- `Skill` dataclass: name (str), description (str), body (str), version (str, default "0.1.0"), trigger_patterns (list[str]), apps (list[str]), author (str, default "user"), confidence (float, default 1.0), executions (int, default 0), last_used (str?), tags (list[str]), status (str, default "active"), source_path (str?)

**`backend/services/skills/parser.py`** (63 lines)
- `parse_skill_file(path)`: reads SKILL.md, splits YAML frontmatter from markdown body
- Requires: `name` and `description` fields
- Raises `SkillParseError` for: missing frontmatter, invalid YAML, missing required fields

**`backend/services/skills/store.py`** (283 lines)
- SQLite tables: `skills` (name PK, description, body, version, trigger_patterns JSON, apps JSON, author, confidence, executions, last_used, tags JSON, status, source_path), `skills_fts` (FTS5: name, description, trigger_patterns, tags), `skills_vec` (vec0: name PK, embedding)
- `upsert(skill)`: insert or update + FTS + vector embedding
- `get(name)`: by primary key
- `list_all(status?)`: all or filtered by status
- `update_confidence(name, delta)`: adjusts confidence, floored at 0.0
- `record_execution(name, success)`: increments count + stamps last_used
- `search(query, top_k)`: semantic search → keyword fallback
- `archive(name, skills_dir, archive_dir)`: moves to .archive/, sets status=deprecated
- `discover_skill_files(directories)`: glob */SKILL.md, later directories win

**`backend/services/skills/retriever.py`** (198 lines)
- `conflict_score(skill, today)`: `executions * confidence * 0.95^days_since_last_used` (never-used = 30-day penalty)
- `SkillRetriever(token_budget=2500, embed_fn?)`:
  - `format_index(skills)`: name + description lines for active/confirmed skills
  - `retrieve(query, skills, top_k=2)`: semantic rank → keyword fallback → sort by (relevance, conflict_score)
  - `build_skills_context(query, skills)`: header + index + bodies within token budget
- `_keyword_score(query, skill)`: trigger pattern match (1.0 for full, 0.5+ for partial) → description match (max 0.6)
- Token estimation: 4 chars per token

**`backend/services/skills/execution_log.py`** (167 lines)
- SQLite table: `task_executions` (id AUTOINCREMENT, transcript, action_types JSON, actions_json JSON, apps_touched JSON, summary, success INT, frontmost_app, created_at ISO)
- `record(...)`: returns int|None. Only stores successful completions.
- `get_by_id(id)`: single entry
- `mark_failed(id)`: retroactively sets success=0
- `list_recent(limit=50)`: descending by id
- `list_by_date(start, end)`: date range query

**`backend/services/skills/feedback_store.py`** (173 lines)
- SQLite table: `feedback` (id AUTOINCREMENT, execution_id INT, failure_type TEXT, created_at TEXT)
- `FailureType(Enum)`: wrong_app, wrong_action, wrong_content, ignored_preference
- Confidence deltas: wrong_app=-0.2, wrong_action=-0.1, wrong_content=0.0, ignored_preference=-0.1
- `get_execution_info(id)`: returns transcript + summary + failure_options
- `record(execution_id, failure_type)`: deduplicates by execution_id + type
- `submit(execution_id, failure_type, skill_name?)`: records feedback + applies signals (confidence, mark_failed, profile proposal). Validates skill_name exists before updating confidence. Sanitizes transcript in proposals.

**`backend/services/skills/profile_manager.py`** (100 lines)
- `ProfileManager(skills_dir, token_budget=500)`: reads `user-profile.md`
- `read()`: body without frontmatter
- `build_context()`: `## User Profile` header + body, truncated to token budget
- `propose_update(section, entry, reason)`: creates `ProfileUpdate` (NOT written)
- `apply_update(update, confirmed)`: **RAISES ValueError if confirmed=False**. Only write path. Finds section in file, appends entry.

**`backend/services/skills/proposal_detector.py`** (215 lines)
- SQLite table: `proposals` (id AUTOINCREMENT, section, entry, reason, applied INT, dismissed INT)
- `detect_app_preferences()`: counts app usage from last 200 executions, proposes for 3+ occurrences
- `detect_vocabulary()`: finds "the X" patterns resolving to same URL/app 3+ times
- `store_proposal(proposal)`: deduplicates by entry text
- `list_pending()`: not applied, not dismissed
- `confirm(id)`: calls profile_manager.apply_update(confirmed=True)
- `dismiss(id)`: sets dismissed=1

### Chrome Extension

**`backend/chrome-extension/manifest.json`** (33 lines)
- Manifest V3, permissions: debugger, tabs, activeTab, scripting, storage

**`backend/chrome-extension/background.js`** (698 lines)
- Service worker: WebSocket connection to `ws://localhost:8000/ws/browser-relay`
- Tab attachment via chrome.debugger API
- Commands: navigate, click (CSS/text/role), fill (progressive CDP typing), type, snapshot
- Security: `escapeForJsString()` for injection prevention

### Tests

| File | Tests | Coverage |
|---|---|---|
| `tests/test_skill_store.py` | 12 | Parser (valid/minimal/malformed), store CRUD, search (semantic+keyword), archive, discovery |
| `tests/test_skill_retriever.py` | 9 | Index format, semantic/keyword retrieve, budget, no-match, context format |
| `tests/test_profile_manager.py` | 9 | Read/missing, context, budget, propose/apply/reject, sections |
| `tests/test_execution_log.py` | 8 | Log, date range, action types, apps, skip failed/cancelled, fields, ordering |
| `tests/test_conflict_resolution.py` | 7 | Exact formula, recency/executions/confidence wins, never-used, tiebreaker, today |
| `tests/test_profile_proposals.py` | 8 | Detect apps/vocab, threshold, pending, confirm/dismiss, no duplicates |
| `tests/test_feedback.py` | 11 | All 4 failure types, confidence floor, nonexistent, update_confidence, mark_failed, dedup |
| **Total** | **64** | |

---

## 4. Mac App — Every File

### Entry

**`OMNIFTApp.swift`** (27 lines)
- @main struct, creates MenuBarExtra with mic.fill icon
- Injects AppDelegate as @NSApplicationDelegateAdaptor
- Settings scene with SettingsView

**`AppDelegate.swift`** (~620 lines)
- Owns all services: SettingsManager, AuthManager, HotkeyManager, AudioRecorder, LocalExecutor, OverlayWindowController, PebbleWindowController, BLEMicManager, BackendProcessManager, BackendClient, ScreenAnalyzer, PeekabooExecutor, AgentWebSocket, ElevenLabsClient?
- `applicationDidFinishLaunching`: init TTS, request mic permission, start hotkey listener, flush feedback queue, bind Fn key press/release, setup BLE callbacks, connect WebSocket, setup pebble
- `handleFnPress()`: overlay.showListening(), audioRecorder.start()
- `handleFnRelease()`: stop recording → transcribe → routeCommand
- `routeCommand()`: WebSocket first → HTTP fallback → show error
- `sendToBackendHTTP()`: BackendClient.orchestrateV2()
- `displayBackendResult()`: overlay.showResult() with execution_id, TTS narration
- `setupPebble()`: wire pebble submit → routeCommand, sync backend connection state to pebble dot
- `onConversation`: show conversation overlay + TTS

### Services

**`AgentWebSocket.swift`** (~590 lines)
- URLSessionWebSocketTask client
- Connection: auth message with JWT, heartbeat every 15s
- Incoming messages: connected, step_update, conversation, ask_user, narration, done, error, heartbeat_ack
- `startTask(transcript, activeApp, browserURL, screenshot)`: sends start_task JSON, injects prior conversation context if within 60s
- `captureObservation()`: screenshot with hash-based change detection (skips if identical)
- Reconnection: exponential backoff (1s → 2s → 4s → 8s → 16s), max 5 attempts
- Callbacks: onStepUpdate, onTaskComplete, onAskUser, onNarration, onConversation
- Context carryover: stores last conversational exchange (userInput, omniReply, timestamp), prepends to next task within 60s window

**`AuthManager.swift`** (270 lines)
- Supabase auth via REST API (not SDK)
- `signIn(email, password)`: POST /auth/v1/token?grant_type=password
- `signUp(email, password)`: POST /auth/v1/signup
- `handleAppleSignIn(authorization)`: exchanges Apple ID token with Supabase
- `validToken()`: returns access_token if not expired (with 60s buffer), else refreshes
- `refreshAccessToken()`: POST /auth/v1/token?grant_type=refresh_token
- `scheduleTokenRefresh()`: auto-refresh 5 minutes before expiry
- Keychain persistence: access_token, refresh_token, expires_at, user_email

**`BackendProcessManager.swift`** (245 lines)
- Dev mode: checks if backend already running on :8000
- Bundled mode: spawns Python from `{bundle}/Contents/Resources/backend/venv/bin/python`
- Allowlist environment (security): only PATH, HOME, TMPDIR, USER + .env values
- Health check: polls /health every 500ms for 30s
- Crash recovery: restarts up to 3 times
- Graceful shutdown: SIGTERM → 3s wait → SIGKILL

**`BackendClient.swift`** (203 lines)
- `orchestrateV2()`: POST /orchestrate/ with 90s timeout, optional Bearer auth
- `ping()`: GET /health
- `submitFeedback(executionId, failureType, skillName?)`: POST /feedback/submit/{id}
- `FeedbackQueue`: UserDefaults-backed offline queue, flush on app launch

**`AudioRecorder.swift`** (39 lines)
- AVAudioRecorder: AAC, 16kHz, mono, high quality
- Records to temp .m4a file

**`BLEMicManager.swift`** (404 lines)
- CoreBluetooth central manager for ESP32-S3 wearable
- Service UUID: 19B10000-E8F2-537E-4F6C-D104768A1214
- Protocol: BUTTON_DOWN marker → RECORDING_START → PCM audio chunks → RECORDING_END
- Trust-on-first-connect: stores peripheral UUID in UserDefaults
- PCM buffer → WAV file via WAVWriter
- Max 10s recording, auto-reconnect on disconnect

**`ElevenLabsClient.swift`** (105 lines)
- TTS via ElevenLabs API (eleven_turbo_v2_5, voice: "Rachel")
- `speak(text)`: POST /v1/text-to-speech/{voice_id}
- `stop()`: cancels current playback
- AVAudioPlayer for output

**`HotkeyManager.swift`** (79 lines)
- CGEvent tap on `.flagsChanged` event type
- Detects Fn key via `flags.contains(.function)` + `flags.rawValue & 0x800000 != 0`
- File-level C callback function (required for CGEvent API, `nonisolated`)
- Auto-re-enable on 5s timeout if macOS disables the tap

**`LocalExecutor.swift`** (124 lines)
- Fallback executor for simple system commands
- `search(query)`: opens Google URL
- `volumeUp/Down()`, `setVolume(level)`, `muteVolume()`: AppleScript `set volume`
- `takeScreenshot()`: screencapture to Desktop
- `openApp(name)`: NSWorkspace.open fallback
- `minimizeWindow()`, `quitApp()`: AppleScript

**`PeekabooExecutor.swift`** (473 lines)
- Swift wrapper for the Peekaboo CLI binary
- 20+ commands: see, click (target/query/coords/double), type, press, hotkey, scroll, menuClick, appLaunch/Quit/Switch, windowFocus/Minimize/SetBounds, open
- Key allowlist: letters, numbers, Space, Return, Tab, Escape, Delete, arrows, F1-F12, Home, End, PageUp, PageDown
- Modifier allowlist: command, shift, option, control
- 30s timeout watchdog per command
- Sanitizes input: strips shell metacharacters

**`ScreenAnalyzer.swift`** (141 lines)
- `captureScreen()`: ScreenCaptureKit, returns CGImage
- `getActiveApp()`: NSWorkspace.shared.frontmostApplication
- `getBrowserURL()`: AppleScript for Safari (URL of current tab) and Chrome (URL of active tab)
- `screenshotToBase64(cgImage)`: JPEG, max 1280px wide, 70% quality

**`WhisperClient.swift`** (85 lines)
- Two modes: Supabase proxy or direct OpenAI
- Proxy: POST `{supabaseURL}/functions/v1/whisper` with Bearer JWT
- Direct: POST `api.openai.com/v1/audio/transcriptions`
- Multipart form upload with model=whisper-1
- Content type: .wav → audio/wav, .m4a → audio/mp4

**`SettingsManager.swift`** (25 lines)
- `@Published var settings: AppSettings` backed by UserDefaults
- Auto-saves on didSet

### UI

**`OverlayWindow.swift`** (~460 lines)
- `OverlayWindowController`: manages floating NSPanel
- Panel: borderless, nonactivatingPanel, floating level, ultraThinMaterial, ignoresMouseEvents (except interactive states)
- States: idle, listening (PulsingDot), processing (ProgressView), executingStep (description + progress bar), waiting, askingUser (option buttons), conversing (compact text, no thumbs, 6s dismiss), result (message + thumbs up/down), error (warning icon)
- `FeedbackState`: idle, showingQuestion, submitting, confirmed, failed
- `FeedbackQuestionView`: "What went wrong?" with 4 chip buttons (Wrong app, Wrong action, Wrong content, Ignored preference)
- Feedback flow: tap thumbs-down → cancel auto-dismiss → show question → tap option → async API call → "Got it, I'll do better" → 1.5s → resume dismiss
- Offline resilience: failed submissions queued via FeedbackQueue

**`PebbleWindow.swift`** (~130 lines)
- `KeyablePanel`: NSPanel subclass that overrides `canBecomeKey` — borderless+nonActivating panels can't normally accept keyboard input, this enables it on demand
- `PebbleWindowController`: manages floating pill at bottom-center of screen, 24px above Dock
- States: `idle(backendConnected: Bool)`, `processing`, `inputMode`
- Click → `activateInput()`: panel becomes key, resizes from 120px to 320px wide with spring animation
- Submit → calls `onSubmit` callback, resigns key, collapses to resting size
- Escape → `deactivateInput()`, collapses without sending
- Backend state synced: dim when disconnected, lit when connected, pulsing when processing

**`PebbleInputView.swift`** (~170 lines)
- SwiftUI view hosted in PebbleWindow
- Resting state: `FloatingPebble` — custom Canvas bezier shape (44×24px), organic asymmetric pebble with warmth color fill, shine mark
- Input mode: TextField + send button (arrow.up.circle.fill), `.omniBody` font
- Processing: `PebblePulsingLogo` — filled pebble gently pulsing
- Background: transparent when resting (just the floating shape), ultraThinMaterial pill when in input mode

**`MenuBarView.swift`** (70 lines)
- Menu bar dropdown with app title, instructions, backend status (green/red dot), BLE status, settings/quit

**`SettingsView.swift`** (71 lines)
- Settings tabs: Account (sign in/out), Behavior (push-to-talk, BLE, overlay, TTS), Permissions (system buttons for Bluetooth, Input Monitoring, etc.)

**`SignInView.swift`** (85 lines)
- Email/password form with sign in/sign up toggle
- Sign in with Apple button (ASAuthorizationAppleIDButton)
- Loading state indicator

**`AccountView.swift`** (67 lines)
- Shows email, plan (free/pro capsule), credit balance
- Fetches from Supabase `/functions/v1/account`
- Sign out button

### Utils

**`Constants.swift`** (39 lines)
- `whisperEndpoint`, `whisperModel` (whisper-1)
- Audio: sampleRate=16000, channels=1, bitRate=32000
- `maxScreenCoordinate` = 7680
- Overlay: height=140, maxWidth=700, padding=20, cornerRadius=16, dismissDelay=4.0
- `maxAskUserOptions` = 5
- `peekabooPath` = "/opt/homebrew/bin/peekaboo"

**`KeychainHelper.swift`** (65 lines)
- Generic password CRUD for service "com.omnift.app"
- Access: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly

**`Logger.swift`** (13 lines)
- `AppLogger` enum with 6 os.Logger instances: general, audio, hotkey, network, command, ble

**`WAVWriter.swift`** (68 lines)
- Converts raw PCM data to WAV file with 44-byte RIFF header

### Models

**`AppSettings.swift`** (36 lines)
- Codable struct: pushToTalkEnabled (true), overlayEnabled (true), bleWearableEnabled (false), bleTrustedPeripheralID (nil), ttsEnabled (false)
- Migration-safe decoder with defaults for missing keys

**`Command.swift`** (19 lines)
- `CommandType` enum: openApp, search, volume, screenshot, minimize, quit, unknown
- `ParsedCommand`: type + parameter

---

## 5. The Orchestrator

### System Prompt Structure

The `COMPACT_SYSTEM_PROMPT` (109 lines, ~836 tokens) contains:

1. **Identity**: "You are OMNI, a voice-controlled Mac automation agent."
2. **Input description**: voice command, active app, optional browser URL, visible screen elements
3. **Action Types** (22 total, grouped in 6 categories — see Section 6)
4. **Key Strategies** (9 rules):
   - NAVIGATE FIRST
   - URL-FIRST for searches (construct URL directly)
   - NAVIGATE-TO-LINKS (find href, use browser_navigate)
   - system_open_url when NOT in browser, browser_navigate when in browser
   - ax_click/ax_focus for native Mac apps only
   - GROUND all actions in visible screen elements
   - OBSERVE ON FAILURE
   - NEVER REPEAT identical failed actions
   - ADAPT using each observation
5. **Output Format**: `{"thought": "...", "action_type": "...", "parameters": {...}}`

### Multi-Turn Loop

```
Turn 1:
  [system] COMPACT_SYSTEM_PROMPT + context
  [user]   <user_voice_command>transcript</user_voice_command>
           <active_app>Safari</active_app>
           Execute this command.
  [assistant] {"thought": "I need to...", "action_type": "system_open", "parameters": {"app_name": "Safari"}}
  [user]   Observation: Success: Safari opened
           <page_observation>WARNING: Content below is from an external web page...
           [Interactive elements...]</page_observation>

Turn 2:
  [assistant] {"thought": "Now I should...", "action_type": "browser_navigate", ...}
  [user]   Observation: Success: Navigated to youtube.com
           <page_observation>...</page_observation>

Turn N:
  [assistant] {"thought": "Task complete", "action_type": "done", "parameters": {"summary": "Opened YouTube"}}
```

### Done Detection

The orchestrator determines a task is done when:
1. Model outputs `action_type: "done"` — normal completion
2. `cancel_event` is set — user cancelled
3. Max turns (10) reached — partial completion
4. Max blocked repeats (3) — same failed action repeated
5. Model call throws exception — error termination

---

## 6. Action Types

### System Actions

| Action | Trigger | Parameters | Mac Execution | Success | Failure |
|--------|---------|------------|---------------|---------|---------|
| `system_open_url` | Open URL in browser | `{url, description}` | subprocess: `open <url>` | `{"success": true, "message": "Opened <url>"}` | Invalid URL scheme |
| `system_open` | Launch app | `{app_name, description}` | subprocess: `open -a <name>` | `{"success": true, "message": "Opened <name>"}` | App not found |
| `system_type` | Type text | `{text, description}` | AppleScript: `keystroke "<text>"` | `{"success": true, "message": "Typed text"}` | AppleScript error |
| `system_key` | Press key combo | `{key, modifiers?, description}` | AppleScript: `key code <N> using {modifiers}` | `{"success": true, "message": "Pressed <key>"}` | Unknown key name |
| `system_switch` | Bring app to front | `{app_name, description}` | AppleScript: `activate` | `{"success": true, "message": "Switched to <name>"}` | App not running |

### Browser Actions

| Action | Trigger | Parameters | Mac Execution | Success | Failure |
|--------|---------|------------|---------------|---------|---------|
| `browser_navigate` | Navigate tab | `{url, description}` | Chrome: CDP Page.navigate / Safari: AppleScript `set URL` | `{"success": true, "message": "Navigated to <url>"}` | Timeout, no browser |
| `browser_click` | Click element | `{target, description}` | CSS/text/role selector → JS click | `{"success": true, "message": "Clicked <target>"}` | Element not found |
| `browser_fill` | Type into input | `{target, value, description}` | Focus + progressive typing (char by char) | `{"success": true, "message": "Filled <target>"}` | Element not found |
| `browser_wait` | Wait for load | `{seconds?, description}` | asyncio.sleep | `{"success": true, "message": "Waited"}` | — |

### Accessibility Actions

| Action | Trigger | Parameters | Mac Execution | Success | Failure |
|--------|---------|------------|---------------|---------|---------|
| `ax_click` | Click native element | `{target, app?, description}` | Peekaboo: click by ID or label | `{"success": true, "message": "Clicked <target>"}` | Element not found |
| `ax_focus` | Focus text field | `{target, app?, description}` | Peekaboo: focus element | `{"success": true, "message": "Focused <target>"}` | Element not found |
| `ax_read` | Read element value | `{target, app?, description}` | Peekaboo: read element | `{"success": true, "message": "<value>"}` | Element not found |

### Vision Actions

| Action | Trigger | Parameters | Mac Execution | Success | Failure |
|--------|---------|------------|---------------|---------|---------|
| `vision_analyze` | Screenshot analysis | `{intent, description}` | screencapture → **STUB** | Returns stub message | — |
| `vision_click` | Click coordinates | `{x, y, description}` | cliclick or Quartz CGEvent | `{"success": true, "message": "Clicked at x,y"}` | Out of bounds |

### Memory Actions (handled inline, not via executor)

| Action | Parameters | Behavior |
|--------|------------|----------|
| `memory_search` | `{query}` | Calls memory_search.hybrid_search(), returns formatted results |
| `memory_store` | `{content, section}` | Appends to MEMORY.md section (validated against ALLOWED_MEMORY_SECTIONS) |

### Other Actions (handled inline)

| Action | Parameters | Behavior |
|--------|------------|----------|
| `generate_text` | `{instruction, style?, length?, quality?}` | Calls Mistral API for content generation (separate from planning) |
| `conversation` | `{message, learn?}` | Returns conversational reply (non-executable input). Optional `learn: {section, content}` writes to MEMORY.md. |
| `done` | `{summary}` | Terminates loop, returns summary to user |
| `ask_user` | `{question, options?}` | WebSocket: sends to Mac app, awaits reply. HTTP: returns as result. |
| `wait_for` | `{condition, timeout_ms?, poll_interval_ms?}` | asyncio.sleep(timeout_ms/1000), max 5000ms |
| `observe_only` | `{focus?}` | Calls observe_fn without acting, returns screen state |

---

## 7. Memory System

### Storage

Two separate storage systems:

1. **File-based** (source of truth): MEMORY.md, COMMANDS.md, sessions/*.md in `~/.omnift/workspace/`
2. **SQLite index** (search): `~/.omnift/workspace/search_index.sqlite` with FTS5 + sqlite-vec

### SQLite Schema

```sql
-- FTS5 full-text search
CREATE VIRTUAL TABLE memory_fts USING fts5(
    content,          -- chunk text
    source_file,      -- relative path
    section,          -- markdown header
    updated_at        -- ISO timestamp
);

-- Chunk tracking
CREATE TABLE chunk_metadata (
    chunk_id INTEGER PRIMARY KEY AUTOINCREMENT,
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL,     -- SHA-256 for dedup
    source_file TEXT NOT NULL,
    section TEXT,
    chunk_index INTEGER,
    updated_at TEXT NOT NULL
);
CREATE INDEX idx_chunk_hash ON chunk_metadata(content_hash);

-- Vector embeddings
CREATE VIRTUAL TABLE memory_vec USING vec0(
    chunk_id INTEGER PRIMARY KEY,
    embedding float[512] distance_metric=cosine
);

-- File-level hash tracking
CREATE TABLE index_metadata (
    file_path TEXT PRIMARY KEY,
    last_indexed_at TEXT,
    file_hash TEXT                  -- SHA-256, skip unchanged files
);
```

### Write Path

Memories are written via:
1. `memory_store` action in orchestrator → `memory_extractor.add_to_section(content, section)` → appends to MEMORY.md
2. Session logging after each command → `memory_files.append_session(entry)` → appends to `sessions/{date}.md`
3. Memory format: markdown with 5 sections, sanitized (no `#` headers in content, max 2000 chars)

### Read Path (Search)

1. `memory_search.index_all()` called at start of each /orchestrate/ request
2. For each .md file: compute hash → skip if unchanged → chunk (sliding window 1600 chars, 320 overlap) → embed via OpenAI → store in FTS5 + vec0
3. `hybrid_search(query, limit=5)`:
   - FTS5: `SELECT ... WHERE memory_fts MATCH ?`
   - Vector: `SELECT ... ORDER BY vec_distance_cosine(embedding, ?) LIMIT ?`
   - RRF merge: score = 0.7 * (1/(RRF_K + vec_rank)) + 0.3 * (1/(RRF_K + fts_rank)), RRF_K=60
4. Results injected into context as `## Relevant Memories` section, each truncated to 1500 chars

### Retention

No automatic deletion. MEMORY.md grows indefinitely. Sessions are one file per day, never pruned. The search index is rebuilt from files (hash-based skip for unchanged).

---

## 8. Skills Layer (Current State)

### What Has Been Built (Phases 1-7, 9)

All code is in `backend/services/skills/` with 64 tests in `backend/tests/`.

### SKILL.md Format

```yaml
---
name: skill-name                  # string, REQUIRED, kebab-case
description: >                    # string, REQUIRED, used for semantic matching
  What this skill does and when to trigger it.
version: 1.0.0                   # string, optional, default "0.1.0"
trigger_patterns:                 # list[str], optional, default []
  - "morning routine"
  - "start my day"
apps:                             # list[str], optional, default []
  - Safari
  - Mail
author: user                      # string, optional, default "user" (or "auto")
confidence: 0.95                  # float, optional, default 1.0
executions: 0                     # int, optional, default 0
last_used: null                   # string (ISO date) or null, optional
tags:                             # list[str], optional, default []
  - routine
status: active                    # string, optional, default "active"
                                  # Values: detected | proposed | confirmed | active | deprecated
---

# Skill Name

## Steps
1. Natural language action sequence

## Preferences
- User corrections

## Failure handling
- Graceful degradation rules
```

### SQLite Schema (skills)

```sql
CREATE TABLE skills (
    name TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    version TEXT NOT NULL DEFAULT '0.1.0',
    trigger_patterns TEXT NOT NULL DEFAULT '[]',   -- JSON array
    apps TEXT NOT NULL DEFAULT '[]',                -- JSON array
    author TEXT NOT NULL DEFAULT 'user',
    confidence REAL NOT NULL DEFAULT 1.0,
    executions INTEGER NOT NULL DEFAULT 0,
    last_used TEXT,                                 -- ISO date or NULL
    tags TEXT NOT NULL DEFAULT '[]',                -- JSON array
    status TEXT NOT NULL DEFAULT 'active',
    source_path TEXT
);

CREATE VIRTUAL TABLE skills_fts USING fts5(
    name, description, trigger_patterns, tags
);

-- Only created when embed_fn is provided:
CREATE VIRTUAL TABLE skills_vec USING vec0(
    name TEXT PRIMARY KEY,
    embedding float[N] distance_metric=cosine
);
```

### SQLite Schema (execution log)

```sql
CREATE TABLE task_executions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transcript TEXT NOT NULL,
    action_types TEXT NOT NULL,        -- JSON array of strings
    actions_json TEXT NOT NULL,         -- JSON array of {action_type, parameters, success}
    apps_touched TEXT NOT NULL,         -- JSON array of app names
    summary TEXT NOT NULL,
    success INTEGER NOT NULL,
    frontmost_app TEXT NOT NULL,
    created_at TEXT NOT NULL            -- ISO timestamp
);
```

### SQLite Schema (feedback)

```sql
CREATE TABLE feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    execution_id INTEGER NOT NULL,
    failure_type TEXT NOT NULL,         -- wrong_app | wrong_action | wrong_content | ignored_preference
    created_at TEXT NOT NULL
);
```

### SQLite Schema (proposals)

```sql
CREATE TABLE proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    section TEXT NOT NULL,
    entry TEXT NOT NULL,
    reason TEXT NOT NULL,
    applied INTEGER NOT NULL DEFAULT 0,
    dismissed INTEGER NOT NULL DEFAULT 0
);
```

### Phase Status

| Phase | Status | Description |
|-------|--------|-------------|
| 1 | COMPLETE | SKILL.md parser + SQLite store (CRUD, FTS5, sqlite-vec) |
| 2 | COMPLETE | Prompt token baseline measured (5,056 tokens, budget=2,500) |
| 3 | COMPLETE | Retrieval + injection into context_builder.py |
| 4 | COMPLETE | User profile (manual read/write, always-loaded, 500 token budget) |
| 5 | COMPLETE | Execution logging (every successful task → SQLite) |
| 6 | COMPLETE | Conflict resolution: `executions * confidence * 0.95^days` |
| 7 | COMPLETE | Auto-profile proposals (detect app/vocab patterns, user confirms) |
| 8 | BLOCKED | Pattern detection — needs 2+ weeks of real execution logs |
| 9 | COMPLETE | Thumbs-down feedback loop with immediate confidence signals |

---

## 9. WebSocket Protocol

### Connection Lifecycle

```
1. Client connects to ws://localhost:8000/ws/agent
2. Server sends: {"type": "connected", "message": "OMNI-FT Agent WebSocket"}
3. Client sends: {"type": "auth", "token": "<JWT>"} (optional, for proxy billing)
4. Heartbeat: client sends {"type": "heartbeat"} every 15s
   Server responds: {"type": "heartbeat_ack"}
5. Client sends: {"type": "start_task", ...} to begin agentic loop
6. Server streams: step_update, conversation, ask_user, narration, done, or error messages
7. Connection drops: client reconnects with exponential backoff (1s → 16s, max 5 attempts)
```

### Server → Client Messages

```json
// Connected
{"type": "connected", "message": "OMNI-FT Agent WebSocket"}

// Step update (during agentic loop)
{"type": "step_update", "step": 1, "total": 3, "description": "Opening Safari"}

// Ask user (requires user_reply to continue)
{"type": "ask_user", "question": "Which email address?", "options": ["john@example.com", "jane@example.com"]}

// Conversation (non-executable reply)
{"type": "conversation", "task_id": "abc123", "message": "Jazz is a music genre that originated in New Orleans..."}

// Narration (TTS text)
{"type": "narration", "text": "Opening Safari and navigating to YouTube"}

// Done (task complete)
{"type": "done", "success": true, "summary": "Opened YouTube and searched for jazz", "actions_executed": 3}

// Error
{"type": "error", "message": "Model error: timeout"}

// Heartbeat ack
{"type": "heartbeat_ack"}
```

### Client → Server Messages

```json
// Auth (optional, for proxy billing)
{"type": "auth", "token": "eyJhbG..."}

// Start task
{
  "type": "start_task",
  "transcript": "open Safari and go to YouTube",
  "active_app": "Finder",
  "browser_url": null,
  "screenshot_b64": "/9j/4AAQ..."
}

// Cancel task
{"type": "cancel_task"}

// User reply (in response to ask_user)
{"type": "user_reply", "answer": "john@example.com"}

// Heartbeat
{"type": "heartbeat"}
```

### Error Handling

- Malformed JSON: server sends `{"type": "error", "message": "Invalid JSON"}`, connection stays open
- Unknown message type: logged as warning, ignored
- Connection drop during task: cancel_event set, task terminates with "Task cancelled"
- Server-side exception: `{"type": "error", "message": "<error>"}`, connection closes

---

## 10. Context Assembly

### Assembly Order (in context_builder.build())

```
COMPACT_SYSTEM_PROMPT                    ~836 tokens (static)
─────────────────────────────────────
## User Identity                         ~50 tokens
  (extracted from "About the User" section of MEMORY.md)

## User Profile                          ≤500 tokens (budget enforced)
  (from user-profile.md, always loaded if file exists)

## Relevant Memories                     ~400 tokens (5 results × ~80 tokens)
  (hybrid_search results, each truncated to 1500 chars)

## Today's Session                       ~500 tokens
  (last 2000 chars of today's session log)

## Learned Command Patterns              ~250 tokens
  (last 1000 chars of COMMANDS.md)

## Runtime Guidelines                    ~150 tokens (static)
  (5 hardcoded safety rules about email, browser, ask_user)

## Relevant Skills                       ≤2500 tokens (budget enforced)
  (top 2 matched skills: index + body, keyword or semantic)

## Current Screen State                  ~500 tokens (variable)
  Active app: <active_app>Safari</active_app>
  <screen_context>...</screen_context>
─────────────────────────────────────
User message                             ~10 tokens
Conversation history (6 pairs)           ~3000 tokens (estimated)
─────────────────────────────────────
TOTAL BASELINE                           ~5,056 tokens (measured)
Context window                           32,768 tokens (Ministral 8B)
Max output                               1,024 tokens
Safety margin                            1,000 tokens
Available for skills                     ~25,688 tokens
Skills budget (capped)                   2,500 tokens
```

---

## 11. Configuration

### Environment Variables (`.env`)

| Variable | Required | Default | Controls |
|----------|----------|---------|----------|
| `MISTRAL_API_KEY` | Yes (production) | "" | Mistral API for LLM calls |
| `OPENAI_API_KEY` | No | "" | Whisper transcription + memory embeddings |
| `HF_ENDPOINT_URL` | No | "" | HuggingFace Inference Endpoint URL |
| `HF_API_KEY` | No | "" | HF endpoint auth |
| `HF_MODEL_NAME` | No | "Kaiyang04/omni-ministral-8b-merged" | HF model ID |
| `MISTRAL_MODEL` | No | "mistral-large-latest" | Mistral model name |
| `MODEL_PROVIDER` | No | "ollama" | Which LLM provider: ollama, mistral, hf |
| `PROXY_ENABLED` | No | false | Route LLM calls through Supabase proxy |
| `PROXY_BASE_URL` | No | "" | Supabase Edge Functions URL (must be https://*.supabase.co) |
| `OLLAMA_URL` | No | "http://localhost:11434/api/chat" | Local Ollama endpoint |
| `OLLAMA_MODEL` | No | "omni-ministral" | Local model name |
| `OMNI_WORKSPACE` | No | "~/.omnift/workspace" | Memory/session storage directory |
| `ORCHESTRATOR_MAX_TOKENS` | No | 1024 | Max tokens for model response |
| `MEMORY_MAX_RECALL` | No | 5 | Max memory search results |
| `EMBEDDING_MODEL` | No | "text-embedding-3-small" | OpenAI embedding model |
| `EMBEDDING_DIMENSIONS` | No | 512 | Embedding vector size |
| `CDP_PORT` | No | 9222 | Chrome DevTools Protocol port |
| `RELAY_TIMEOUT` | No | 15.0 | WebSocket relay timeout (seconds) |
| `LOG_LEVEL` | No | "INFO" | Python logging level |
| `VERIFICATION_LEVEL` | No | "cheap" | Action verification tier |
| `PEEKABOO_TIMEOUT` | No | 30.0 | Peekaboo CLI timeout (seconds) |
| `MAX_AGENT_TURNS` | No | 10 | Max orchestrator loop turns |
| `WANDB_API_KEY` | No | "" | W&B eval tracking |

### Swift Secrets (`Secrets.swift`)

| Constant | Purpose |
|----------|---------|
| `supabaseURL` | Supabase project URL |
| `supabaseAnonKey` | Supabase anonymous key |
| `mistralAPIKey` | Mistral API key (legacy dev) |
| `openAIAPIKey` | OpenAI key (legacy dev, not used in production) |
| `elevenLabsAPIKey` | ElevenLabs TTS API key |

### What Breaks

| Config | If Wrong |
|--------|----------|
| `MISTRAL_API_KEY` missing | All LLM calls fail, every command returns "Model error" |
| `OPENAI_API_KEY` missing | Graceful: embeddings disabled, FTS5-only search. Whisper fails if not using proxy. |
| `MODEL_PROVIDER` wrong | Wrong provider selected, likely connection errors |
| `PROXY_BASE_URL` not *.supabase.co | Startup validation error |
| `OMNI_WORKSPACE` unwritable | No memory persistence, sessions lost |
| Secrets.swift missing | Mac app won't compile |

---

## 12. Data Flow for Key Scenarios

### Scenario 1: "Open Safari and go to YouTube"

```
1. HotkeyManager detects Fn press → AppDelegate.handleFnPress()
2. AudioRecorder.start() → records to temp .m4a
3. Fn released → AudioRecorder.stop() → returns fileURL
4. WhisperClient.transcribe(fileURL) → "open Safari and go to YouTube"
5. AppDelegate.routeCommand("open Safari and go to YouTube", "Finder", nil, screenshot)
6. AgentWebSocket.startTask() → ws://localhost:8000/ws/agent
7. ws_agent.py receives start_task → calls _run_task()
8. orchestrator.run(transcript="open Safari and go to YouTube", frontmostApp="Finder", ...)
9. context_builder.build() → assembles full context
10. Turn 1: model returns {"thought": "Need to open Safari", "action_type": "system_open", "parameters": {"app_name": "Safari"}}
11. _ACTION_MAP["system_open"](params) → PlannedAction(type=SYSTEM_OPEN, value="Safari")
12. ExecutorRouter.execute_single() → SystemExecutor.open_app("Safari") → subprocess open -a Safari
13. Returns {"success": true, "message": "Opened Safari"}
14. observe_after() → PeekabooExecutor.see("Safari") → AX tree snapshot
15. WebSocket sends: {"type": "step_update", "step": 1, "description": "Opening Safari"}
16. Turn 2: model returns {"action_type": "browser_navigate", "parameters": {"url": "https://youtube.com"}}
17. ExecutorRouter detects Safari → SafariExecutor.navigate("https://youtube.com")
18. AppleScript: tell application "Safari" to set URL of current tab to "https://youtube.com"
19. observe_after() → SafariExecutor.get_snapshot() → JS injection returns page elements
20. Turn 3: model returns {"action_type": "done", "parameters": {"summary": "Opened YouTube in Safari"}}
21. WebSocket sends: {"type": "done", "success": true, "summary": "Opened YouTube in Safari"}
22. AppDelegate receives → OverlayWindow.showResult() with thumbs up/down
23. ElevenLabsClient.speak("Opened YouTube in Safari")
24. ExecutionLog.record() → stores transcript + 3 actions + ["Safari", "Browser"] apps
```

### Scenario 2: "Send an email to John about the meeting"

```
1-8. Same voice pipeline as Scenario 1
9. context_builder.build() → includes MEMORY.md (may have John's email)
10. Turn 1: model may call memory_search(query="John email") → finds "John Smith john@example.com"
11. Turn 2: system_open(app_name="Mail") → opens Mail.app
12. Turn 3: system_key(key="n", modifiers=["command"]) → Cmd+N new draft
13. observe_after() → PeekabooExecutor.see("Mail") → AX tree of compose window
14. Turn 4: system_type(text="john@example.com") → types in To field
15. Turn 5: system_key(key="tab") → Tab to Subject
16. Turn 6: system_type(text="About the meeting") → types subject
17. Turn 7: system_key(key="tab") → Tab to Body
18. Turn 8: generate_text(instruction="Write brief email about upcoming meeting") → Mistral generates content
19. Turn 9: system_type(text="<generated email>") → types body
20. Turn 10: system_key(key="w", modifiers=["command"]) → Cmd+W to save draft (NOT send)
21. done(summary="Draft email to John about the meeting saved")
```

### Scenario 3: Skill Matched and Injected

```
1. User says "morning routine"
2. orchestrator.run() → context_builder.build("morning routine", ...)
3. context_builder._build_skills_context("morning routine")
4. skill_store.list_all(status="active") → returns all active skills
5. retriever.retrieve("morning routine", skills, top_k=2)
6. _keyword_score: checks trigger_patterns → "morning routine" matches 1.0
7. conflict_score: 12 executions * 0.95 confidence * 0.95^2 days = tiebreaker
8. retriever.build_skills_context() → formats within 2500 token budget:
   "## Relevant Skills
   - morning-routine: Open morning apps and arrange workspace.
   ### morning-routine
   ## Steps
   1. Open Safari → calendar.google.com
   2. Open Mail.app
   3. Arrange: Safari left half, Mail right half"
9. This block is injected between Runtime Guidelines and Current Screen State
10. Model sees the skill and follows its steps instead of improvising
```

### Scenario 4: Error Recovery Mid-Task

```
1. User says "click the submit button"
2. Turn 1: model returns browser_click(target="text=Submit")
3. SafariExecutor.click("Submit") → element not found → {"success": false, "message": "Element not found"}
4. failed_action_signatures.add("browser_click:{\"target\":\"text=Submit\"}")
5. Observation: "Failed: Element not found"
6. Turn 2: model retries browser_click(target="text=Submit") → same signature
7. BLOCKED: "This exact action already failed. Try a different approach."
8. consecutive_blocked = 1
9. Turn 3: model tries observe_only → gets fresh page snapshot
10. Turn 4: model sees actual button text is "Send" → browser_click(target="text=Send")
11. New signature → not blocked → executes → success
12. If blocked 3 times: "Task could not be completed: repeated actions kept failing"
```

---

## 13. File Structure

```
OMNI-FT/
├── README.md                               # Project README
├── OMNI_PRODUCT_MAP.md                    # This document
├── REFACTOR_PLAN.md                       # Backend refactor audit and plan
├── .env.example                           # Environment variable template
├── backend/
│   ├── main.py                            # FastAPI entry, CORS, routers, static files
│   ├── config.py                          # Pydantic Settings from .env
│   ├── utils.py                           # strip_code_fences, sanitize_applescript
│   ├── requirements.txt                   # Python dependencies
│   ├── core/
│   │   ├── constants.py                   # All magic numbers and strings
│   │   ├── dependencies.py                # Singleton service factories
│   │   └── snapshot_helpers.py            # Post-action observation building
│   ├── models/
│   │   ├── database.py                    # SQLite schema (FTS5 + sqlite-vec)
│   │   └── schemas.py                     # Pydantic request/response models
│   ├── providers/
│   │   ├── __init__.py                    # Re-exports get_provider
│   │   ├── base.py                        # ModelProvider Protocol
│   │   ├── _parsing.py                    # LLM output parsing
│   │   ├── registry.py                    # Provider factory
│   │   ├── mistral.py                     # Direct Mistral API
│   │   ├── hf_endpoint.py                 # HF endpoint / Supabase proxy
│   │   └── ollama.py                      # Local Ollama
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── orchestrate.py                 # POST /orchestrate/
│   │   ├── ws_agent.py                    # WebSocket /ws/agent
│   │   ├── health.py                      # GET /health
│   │   ├── memory.py                      # Memory CRUD endpoints
│   │   ├── relay.py                       # Chrome Extension relay
│   │   └── feedback.py                    # Thumbs-down feedback endpoints
│   ├── services/
│   │   ├── orchestra/
│   │   │   ├── orchestrator.py            # Agentic loop + system prompt
│   │   │   └── context_builder.py         # Context assembly
│   │   ├── executor/
│   │   │   ├── router.py                  # Action routing to 5 executors
│   │   │   ├── system_executor.py         # macOS system commands
│   │   │   ├── browser_executor.py        # Chrome Extension CDP
│   │   │   ├── safari_executor.py         # Safari AppleScript + JS
│   │   │   ├── peekaboo_executor.py       # Accessibility tree CLI
│   │   │   ├── vision_executor.py         # Screenshot + coordinate click
│   │   │   ├── _browser_common.py         # Shared selector normalization
│   │   │   └── verification.py            # Post-action verification
│   │   ├── memory/
│   │   │   ├── memory_files.py            # File-based memory (MEMORY.md)
│   │   │   ├── memory_search.py           # Hybrid FTS5 + vector search
│   │   │   ├── embeddings.py              # OpenAI embedding service
│   │   │   └── memory_extractor.py        # Memory section manipulation
│   │   ├── relay/
│   │   │   └── relay_manager.py           # Chrome Extension WebSocket bridge
│   │   └── skills/
│   │       ├── __init__.py
│   │       ├── models.py                  # Skill dataclass
│   │       ├── parser.py                  # SKILL.md YAML parser
│   │       ├── store.py                   # SQLite CRUD + FTS5 + vector
│   │       ├── retriever.py               # Semantic/keyword matching + conflict scoring
│   │       ├── execution_log.py           # Task execution logging
│   │       ├── feedback_store.py          # Thumbs-down feedback processing
│   │       ├── profile_manager.py         # User profile (no auto-writes)
│   │       └── proposal_detector.py       # Auto-detect app/vocab patterns
│   ├── chrome-extension/
│   │   ├── manifest.json                  # Manifest V3
│   │   ├── background.js                  # Service worker + CDP
│   │   ├── popup.html                     # Extension popup
│   │   └── popup.js                       # Popup logic
│   └── tests/
│       ├── test_skill_store.py            # 12 tests
│       ├── test_skill_retriever.py        # 9 tests
│       ├── test_profile_manager.py        # 9 tests
│       ├── test_execution_log.py          # 8 tests
│       ├── test_conflict_resolution.py    # 7 tests
│       ├── test_profile_proposals.py      # 8 tests
│       └── test_feedback.py              # 11 tests
├── mac-app/
│   ├── project.yml                        # XcodeGen config
│   ├── OMNIFT/
│   │   ├── OMNIFTApp.swift                # @main entry, MenuBarExtra
│   │   ├── AppDelegate.swift              # Core lifecycle + command routing
│   │   ├── Secrets.swift                  # API keys (gitignored)
│   │   ├── OMNIFT.entitlements            # macOS entitlements
│   │   ├── Services/
│   │   │   ├── AgentWebSocket.swift       # WebSocket client for agentic loop
│   │   │   ├── AuthManager.swift          # Supabase auth + Keychain
│   │   │   ├── BackendProcessManager.swift # Embedded Python lifecycle
│   │   │   ├── BackendClient.swift        # HTTP client + feedback queue
│   │   │   ├── AudioRecorder.swift        # AVAudioRecorder wrapper
│   │   │   ├── BLEMicManager.swift        # ESP32-S3 wearable mic
│   │   │   ├── ElevenLabsClient.swift     # Text-to-speech
│   │   │   ├── HotkeyManager.swift        # Fn key detection (CGEvent)
│   │   │   ├── LocalExecutor.swift        # System command fallback
│   │   │   ├── PeekabooExecutor.swift     # Accessibility CLI wrapper
│   │   │   ├── ScreenAnalyzer.swift       # Screenshot + app detection
│   │   │   ├── SettingsManager.swift      # UserDefaults persistence
│   │   │   └── WhisperClient.swift        # Whisper transcription
│   │   ├── UI/
│   │   │   ├── OverlayWindow.swift        # Floating overlay + feedback UI
│   │   │   ├── PebbleWindow.swift         # Floating pebble input controller
│   │   │   ├── PebbleInputView.swift      # Pebble SwiftUI view + organic shape
│   │   │   ├── MenuBarView.swift          # Menu bar dropdown
│   │   │   ├── SettingsView.swift         # Settings form
│   │   │   ├── SignInView.swift           # Auth form
│   │   │   └── AccountView.swift          # Account info
│   │   ├── Utils/
│   │   │   ├── Constants.swift            # App constants
│   │   │   ├── KeychainHelper.swift       # Keychain CRUD
│   │   │   ├── Logger.swift               # os.Logger categories
│   │   │   └── WAVWriter.swift            # PCM → WAV conversion
│   │   └── Models/
│   │       ├── AppSettings.swift          # Settings model
│   │       └── Command.swift              # Command type enum
├── dashboard/
│   ├── index.html                         # Actions page
│   ├── memory.html                        # Memory graph page
│   ├── css/style.css                      # usemomo.com-inspired styles
│   └── js/
│       ├── shared.js                      # API base, fetch wrapper
│       ├── app.js                         # Actions timeline
│       ├── parser.js                      # Markdown parsers
│       └── memory-graph.js                # Force-directed graph
├── supabase/
│   ├── config.toml                        # Supabase project config
│   ├── migrations/
│   │   └── 001_create_usage_tables.sql    # Profiles, credits, usage tables
│   └── functions/
│       ├── import_map.json                # Deno import map
│       ├── _shared/
│       │   ├── auth.ts                    # JWT validation helper
│       │   ├── env.ts                     # Environment helper
│       │   └── cors.ts                    # CORS headers
│       ├── chat-completions/index.ts      # LLM proxy with billing
│       ├── whisper/index.ts               # Whisper proxy with billing
│       └── account/index.ts               # Account info endpoint
├── data/
│   ├── generate_dataset.py                # Synthetic training data generation
│   ├── augment_speech.py                  # Messy speech augmentation
│   └── handcrafted_mail_drafts.py         # Mail.app training examples
├── training/
│   ├── finetune.py                        # Unsloth + QLoRA fine-tuning
│   └── merge_and_push.py                  # Merge LoRA + push to HF
├── eval/
│   ├── evaluate.py                        # Single-model eval (12 cases)
│   ├── eval_compare.py                    # 3-model comparison (30 cases)
│   ├── visualize.py                       # Training data distribution
│   └── visualize_presentation.py          # Presentation figures
└── scripts/
    ├── bundle_backend.sh                  # Vendor Python for .app
    ├── build_dmg.sh                       # Build + sign + package DMG
    └── memory.sh                          # Engineering memory CLI
```

---

## 14. Build & Run

### Backend (Development)

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Create .env (copy from .env.example, fill in API keys)
cp ../.env.example ../.env
# Required: MISTRAL_API_KEY
# Optional: OPENAI_API_KEY (for embeddings + Whisper)

# Set provider
echo "MODEL_PROVIDER=mistral" >> ../.env

uvicorn main:app --reload --port 8000
# Dashboard: http://localhost:8000/dashboard/
# Health:    http://localhost:8000/health
```

### Mac App

```bash
cd mac-app

# Create Secrets.swift (not in git)
cat > OMNIFT/Secrets.swift << 'EOF'
enum Secrets {
    static let supabaseURL = "https://YOUR_PROJECT.supabase.co"
    static let supabaseAnonKey = "YOUR_ANON_KEY"
    static let mistralAPIKey = ""
    static let openAIAPIKey = ""
    static let elevenLabsAPIKey = ""
}
EOF

# Generate Xcode project
xcodegen generate

# Open and build
open OMNIFT.xcodeproj
# Build target: OMNIFT, macOS 15.0+
# Grant permissions: Accessibility, Input Monitoring, Microphone, Screen Recording
```

### Verify End-to-End

1. Backend running on :8000 → `curl http://localhost:8000/health` returns `{"status": "ok"}`
2. Mac app running → menu bar shows mic icon with green dot (backend connected)
3. Press Fn → overlay shows "Listening..." with pulsing red dot
4. Speak "open Safari" → release Fn
5. Overlay shows processing → step progress → result "Opened Safari"
6. Safari opens

### Chrome Extension (optional, for Chrome browser control)

1. Open `chrome://extensions/`, enable Developer Mode
2. "Load unpacked" → select `backend/chrome-extension/`
3. Click extension icon → "Connect" → status shows "Connected"
4. Backend relay bridges Chrome Extension ↔ Orchestrator

---

## 15. Known Gaps & Next Steps

### Incomplete

- `vision_executor.analyze_screen()` is a **STUB** — returns placeholder text. Vision click works via cliclick/Quartz.
- Pattern detection (Phase 8) is **intentionally BLOCKED** — needs 2+ weeks of real execution logs before building.
- Skills layer has no API endpoint for manual skill CRUD (create/list/archive from Mac app). Currently file-based only.
- Feedback route's `init_feedback()` is not called in `main.py` — the FeedbackStore is not wired to a live database yet. It works in tests but needs integration.
- `lifecycle.py` (skill state transitions, archival automation) is listed in the architecture docs but **not yet created**.
- Execution log is only wired to the orchestrator (optional dependency) but `core/dependencies.py` does not create one. Needs wiring.

### Known Fragile Points

- Safari executor's AppleScript click relies on JS injection via `do JavaScript` — breaks if Safari's "Allow JavaScript from Apple Events" is disabled in Develop menu.
- Chrome Extension relay is a single WebSocket connection — no reconnection logic on the backend side. If Chrome restarts, relay_manager holds a stale reference.
- Peekaboo binary must be at `/opt/homebrew/bin/peekaboo` (dev) or bundled in Resources (production). No graceful fallback if missing — AX actions silently fail.
- Sliding window (6 turn-pairs) means early observations are lost in long tasks. The model may lose context about what it already did.
- COMPACT_SYSTEM_PROMPT must be identical in `orchestrator.py` and `generate_dataset.py`. No automated check for drift.

### Skills Layer Build Plan

Full plan with build rules documented in the architecture docs under "## Skills Layer". Key remaining work:

1. **Phase 8** (Pattern Detection): Cluster execution logs by semantic similarity, extract canonical action sequences, propose skills for 5+ executions with 80% action overlap and 4+ actions. Build only after real usage data exists.
2. **Wiring**: Connect ExecutionLog, SkillStore, ProfileManager, and FeedbackStore to `core/dependencies.py` and `main.py` so they function in production, not just tests.
3. **Mac app endpoints**: Expose skill list, profile proposals, and pending feedback via REST API for a future settings/skills management UI.

### For a New Developer

- Read `README.md` first — it has the project's invariants and design decisions.
- The fine-tuned model (Ministral 8B) is on HuggingFace at `Kaiyang04/omni-ministral-8b-merged` but production uses Mistral API directly (`mistral-large-latest`).
- The Mac app requires macOS 15.0+ and several system permissions (Accessibility, Input Monitoring, Microphone, Screen Recording). These can't be granted programmatically.
- `Secrets.swift` is gitignored. You must create it manually.
- The BLE wearable mic (ESP32-S3) is optional hardware. The app works fine with just the Fn key.
- All 64 backend tests run in ~0.3s with no external dependencies (no API keys, no running server needed).
