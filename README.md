# OMNI

Source code for the Individual 3rd Year Project (EEEN30330) — *OMNI: an
input-agnostic AI agent with a custom wearable interface*. The repository
collects the firmware, hardware design notes, agent backend, companion app and
supporting tools that together implement the system described in the Final
Report.

OMNI is organised as three independent products that compose into one system:
a voice-first hardware pebble (**OMNI Hardware**), an agentic computer-control
backend (**OMNI Agent-Control**), and a personal knowledge wiki (**OMNI
Memory**). The pebble is brain-agnostic and talks to any MCP-compatible
service; Agent-Control and Memory are two such services that ship in this
repo.

```
           ┌──────────────────────────────────┐
           │   Pebble (OMNI Hardware)          │
           │     push-to-talk + haptics        │
           └────────────┬─────────────────────┘
                        │ BLE / USB
             ┌──────────▼──────────┐
             │  Companion app      │  ← channel selector + history + errors
             └──────────┬──────────┘
                        │ MCP
        ┌───────────────┼────────────────┐
        ▼               ▼                ▼
  ┌─────────┐   ┌───────────────┐   ┌──────────┐
  │ Memory  │   │ Agent-Control │   │ your     │
  │  wiki   │   │ (Mac control, │   │ brain    │
  │         │   │  executors)   │   │ here     │
  └─────────┘   └───────────────┘   └──────────┘
```

## Contextual overview

The wearable PCB captures voice over BLE and forwards the audio to a host
machine. The host runs a Whisper transcription stage, then a Perceive–Plan–
Execute–Observe agent loop that dispatches actions through one of several
executors (browser automation, AppleScript, native macOS APIs, MCP tool calls,
or vision-based fallback). A persistent memory layer stores user context as a
markdown wiki and exposes it through MCP so the agent can recall and update it
during reasoning. End-to-end flow and component selection are described in
chapter 3 of the Final Report.

## The three products

| Folder | Product | Lead surface |
|---|---|---|
| [`hardware/`](hardware/) | **OMNI Hardware** — pebble firmware, PCB docs | ESP32-S3 / Arduino |
| [`agent-control/`](agent-control/) | **OMNI Agent-Control** — voice-driven Mac automation | FastAPI backend + Swift menu-bar app |
| [`memory/`](memory/) | **OMNI Memory** — personal knowledge wiki, MCP-exposed | FastAPI + Swift app |
| [`companion-app/`](companion-app/) | Cross-platform client (iOS, Android, web) | Expo / React Native |
| [`server/`](server/) | `omni-brain` chat backend used by the companion app | FastAPI |
| [`pebble-sdk/`](pebble-sdk/), [`pebble-daemon/`](pebble-daemon/) | Python client + bridging daemon for the pebble wire protocol | Python |

Each subdirectory has its own `README.md` with deeper details.

## Installation

The three subsystems are independent and can be installed separately. All
require Python 3.11+ and (where noted) Node 20+ / Xcode 15+.

Copy the example environment file and populate the required API keys:

```bash
cp .env.example .env        # edit and add ANTHROPIC_API_KEY etc.
```

### Hardware — bring up the mic

```bash
cd hardware/firmware/Jarvis/scripts
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python mic_check.py          # USB-CDC capture + Whisper transcription
```

The Arduino sketch under `hardware/firmware/Jarvis/` is built with the
ESP32 Arduino core (≥ 3.0). See [`hardware/README.md`](hardware/README.md)
for BLE bring-up and the recommended test ordering.

### Agent-Control — backend + Mac app

```bash
cd agent-control/backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
# Dashboard: http://localhost:8000/dashboard/

cd ../mac-app
xcodegen generate && open OMNIFT.xcodeproj
```

### Companion app

```bash
cd companion-app
npm install
npx expo start                 # iOS / Android / web from one codebase
```

### omni-brain chat backend

```bash
cd server
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8001
```

## How to run

A typical end-to-end session uses three processes:

1. **Pebble firmware** flashed to the ESP32-S3 (push-to-talk button captures
   audio and streams it over BLE / USB).
2. **Agent-Control backend** (`uvicorn main:app`) listening on `localhost:8000`
   for transcripts from the Mac app or the companion app.
3. **Mac app** or **companion app** acting as the user-facing client and
   driving the BLE pairing, transcription and overlay.

The pebble's channel selector decides which "brain" picks up a transcript:
Agent-Control for system actions ("open Safari", "type X"), Memory for
personal-wiki commands ("remember I met Jenny today"), or any third-party
brain registered as an MCP server.

## Technical details

- **Wire protocol**: 8 kHz / 16-bit mono PCM streamed in 256-byte chunks every
  20 ms over a custom GATT service with negotiated MTU 517. End-of-stream is
  signalled by a termination packet on a control characteristic. See
  Section 3.2 of the report.
- **Agent loop**: Perceive → Plan → Execute → Observe, implemented in
  `agent-control/backend/services/orchestrator.py`. 21 discrete action types
  are routed through `services/executor/`.
- **Memory architecture**: three-tier (working / episodic / wiki). Wiki pages
  are plain markdown under `~/OMNI/` and exposed to LLM clients through the
  Model Context Protocol via `memory/backend/routes/mcp_server.py`.
- **LLM provider**: defaults to Anthropic's Claude API via
  `agent-control/backend/providers/anthropic.py`. Other providers (Mistral,
  Ollama, HF endpoints) are pluggable through the registry.
- **Fine-tuning**: QLoRA training scripts for a Ministral-8B action-type
  classifier live in `agent-control/training/`. Adapters are gitignored.

## Known issues and future improvements

- BLE 5.0 bandwidth limits the audio link to 8 kHz mono. Migration to BLE 5.2
  LE Audio with the LC3 codec would restore 16 kHz operation.
- The current topology is single-host (one pebble paired to one Mac). A
  multi-device architecture with a single shared agent instance is planned.
- The fine-tuned 8 B parameter model meets accuracy targets but exceeds the
  real-time latency budget on consumer hardware; production traffic continues
  to use the cloud Claude API. On-device inference with a quantised small
  language model is a future direction.
- The macOS build is currently distributed as an ad-hoc-signed disk image.
  Apple Developer ID signing and notarisation are open work.
- Smart-home integration (HomeKit / Matter) and automotive integration
  (CarPlay) are noted as natural extensions but not yet implemented.

## Third-party code and licences

The project depends on the following third-party libraries and tools, used
under their respective licences. Each is referenced where it is first used:

- **ESP-IDF / ESP32 Arduino core** (Espressif, Apache 2.0) — firmware base.
- **bleak** (MIT) — Python BLE GATT client used in `pebble-daemon` and
  development scripts.
- **Whisper** (OpenAI, MIT) — speech-to-text. Either the local
  `openai-whisper` package or the Groq cloud endpoint is used at runtime.
- **FastAPI / Uvicorn** (MIT) — backend HTTP and WebSocket framework.
- **Anthropic Python SDK** (MIT) — used through a thin wrapper in
  `agent-control/backend/providers/anthropic.py`. Claude models are accessed
  via the public API.
- **Unsloth** (Apache 2.0) — QLoRA fine-tuning toolkit used in
  `agent-control/training/`.
- **Expo / React Native** (MIT) — companion app framework.

No GPL-licensed code is included. Vendor schematics in `hardware/docs/` are
referenced from manufacturer datasheets and clearly cited there.

## Repository hygiene

- `.env` is gitignored; copy `.env.example` and populate with your own keys.
- Build artefacts (`build/`, `venv/`, `node_modules/`, `wandb/`,
  `*.safetensors`) are gitignored.
- This repository is the public, academic-submission copy of the project.
  Further documentation lives under [`docs/`](docs/).
