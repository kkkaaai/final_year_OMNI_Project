# OMNI-FT: Voice-Controlled Mac Automation with Fine-Tuned LLM

> Built at the Mistral x Weights & Biases Hackathon (Feb 28 - Mar 1, 2026)

OMNI-FT is a voice-controlled Mac automation system powered by a **fine-tuned Ministral 8B** model. Press the Fn key, speak a command, and the AI decides what action to take — opening apps, navigating browsers, clicking UI elements, managing memory, and more.

## Demo

https://github.com/user-attachments/assets/demo-placeholder

**Demo commands that work:**
- "Open Safari" → launches Safari
- "Search YouTube for jazz music" → constructs URL, navigates directly
- "Click the first video" → finds href in page snapshot, navigates to it
- "Remember I like jazz" → stores preference in long-term memory
- "What music do I like?" → searches semantic memory, recalls preference
- "Open my email" → navigates to Gmail
- "Type hello world" → types via keyboard simulation
- "Save this file" → presses Cmd+S

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│  Mac App (Swift)                                         │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐              │
│  │ Fn Key   │→ │ Whisper  │→ │ Backend  │              │
│  │ Listener │  │ (OpenAI) │  │ Client   │              │
│  └──────────┘  └──────────┘  └────┬─────┘              │
│                                    │                     │
│  ┌──────────────────────────────┐  │                     │
│  │ Overlay UI (step progress)   │  │                     │
│  └──────────────────────────────┘  │                     │
└────────────────────────────────────┼─────────────────────┘
                                     │ WebSocket / HTTP
┌────────────────────────────────────┼─────────────────────┐
│  Backend (FastAPI + Python)        │                     │
│                                    ▼                     │
│  ┌──────────────────────────────────────┐                │
│  │  Agentic Loop                         │                │
│  │  ┌────────────┐  ┌────────────────┐  │                │
│  │  │ Context    │→ │ Fine-Tuned     │  │                │
│  │  │ Builder    │  │ Ministral 8B   │  │                │
│  │  │ (memory +  │  │ (HF Endpoint)  │  │                │
│  │  │  screen)   │  └───────┬────────┘  │                │
│  │  └────────────┘          │            │                │
│  │                   JSON action         │                │
│  │                          │            │                │
│  │  ┌───────────────────────▼──────────┐ │                │
│  │  │ Executor Router                   │ │                │
│  │  │ ┌────────┐ ┌─────────┐ ┌───────┐│ │                │
│  │  │ │System  │ │Browser  │ │Peekaboo││ │                │
│  │  │ │(Apple  │ │(Chrome/ │ │(AX    )││ │                │
│  │  │ │Script) │ │Safari)  │ │(tree) ││ │                │
│  │  │ └────────┘ └─────────┘ └───────┘│ │                │
│  │  └──────────────────────────────────┘ │                │
│  │           │                           │                │
│  │           ▼ observe result            │                │
│  │    loop until "done"                  │                │
│  └──────────────────────────────────────┘                │
│                                                          │
│  ┌──────────────────────────────────────┐                │
│  │ Semantic Memory (sqlite-vec + FTS5)   │                │
│  │ Vector embeddings + keyword search    │                │
│  │ Reciprocal Rank Fusion               │                │
│  └──────────────────────────────────────┘                │
└──────────────────────────────────────────────────────────┘
```

## What Makes This Special

### Fine-Tuned Action Planner
Instead of using a large general-purpose LLM (slow, expensive), we fine-tuned **Ministral 8B** specifically for Mac automation action planning:

- **795 training examples** across 21 action types
- **QLoRA fine-tuning** (4-bit, LoRA rank 16) on Google Colab T4
- **~100ms inference** vs ~2s for large API models
- **Trained on realistic voice patterns** (messy speech, filler words, casual phrasing)

### 21 Action Types
| Category | Actions |
|----------|---------|
| System | `system_open`, `system_open_url`, `system_type`, `system_key`, `system_switch` |
| Browser | `browser_navigate`, `browser_click`, `browser_fill`, `browser_wait` |
| Accessibility | `ax_click`, `ax_focus`, `ax_read` |
| Vision | `vision_analyze`, `vision_click` |
| Memory | `memory_search`, `memory_store` |
| Other | `generate_text`, `done`, `ask_user`, `wait_for`, `observe_only` |

### Key Strategies (Learned by the Model)
1. **URL-First**: For searches, construct the URL directly (`youtube.com/results?search_query=X`) instead of filling search boxes
2. **Navigate-to-Links**: To "click" a link, find its `href` in the page snapshot and use `browser_navigate`
3. **Screen Awareness**: Every command includes a screenshot + DOM snapshot so the model grounds actions in reality
4. **Semantic Memory**: Hybrid vector + keyword search (sqlite-vec + FTS5 with Reciprocal Rank Fusion)

## Project Structure

```
OMNI-FT/
├── data/                    # Training data pipeline
│   ├── generate_dataset.py  # Generate examples via Mistral Large
│   ├── augment_speech.py    # Add messy speech patterns
│   ├── train.jsonl          # 636 training examples
│   └── val.jsonl            # 159 validation examples
│
├── training/                # Model training
│   ├── finetune.py          # Unsloth + QLoRA training script
│   └── merge_and_push.py    # Merge LoRA + push to HF Hub
│
├── eval/                    # Evaluation
│   ├── evaluate.py          # Test model on sample commands
│   └── visualize.py         # Training data distribution chart
│
├── mac-app/                 # Swift Mac application
│   ├── project.yml          # XcodeGen config
│   └── OMNIFT/              # Source files
│       ├── OMNIFTApp.swift   # Entry point (MenuBarExtra)
│       ├── AppDelegate.swift # Push-to-talk + command routing
│       ├── Services/         # Audio, Whisper, Backend, Peekaboo
│       ├── UI/               # Overlay, MenuBar, Settings
│       └── Utils/            # Constants, Logger, Keychain
│
├── backend/                 # FastAPI backend
│   ├── main.py              # Server entry point
│   ├── config.py            # Settings from .env
│   ├── services/
│   │   ├── orchestra/       # Agentic loop (Ministral 8B)
│   │   ├── executor/        # 5-layer execution engine
│   │   ├── memory/          # Semantic memory system
│   │   └── relay/           # Chrome Extension bridge
│   ├── routes/              # API endpoints
│   └── chrome-extension/    # Browser control extension
│
└── README.md
```

## Engineering Memory (Repo-Local)

For coding-session continuity (separate from runtime semantic user memory), use:

- `MEMORY.md` for durable engineering context
- `.memory/sessions/YYYY-MM-DD.md` for daily logs
- `.memory/decisions.md` for decision rationale
- `.memory/handoff.md` for next-session handoff

Helper script:

```bash
scripts/memory.sh init
scripts/memory.sh note "What you changed"
scripts/memory.sh decision "Why an architecture choice was made"
scripts/memory.sh handoff "What to do next"
scripts/memory.sh show
```

## Setup

### Prerequisites
- macOS 15.0+ (Sequoia)
- Xcode + Swift 6.0
- XcodeGen (`brew install xcodegen`)
- Python 3.10+
- Peekaboo CLI (`brew install peekaboo`)

### 1. Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Configure .env
cp ../.env.example .env
# Edit .env with your API keys:
#   HF_ENDPOINT_URL=https://your-endpoint.endpoints.huggingface.cloud/v1/chat/completions
#   HF_API_KEY=hf_...
#   OPENAI_API_KEY=sk-...  (for memory embeddings)

# Start server
uvicorn main:app --reload --port 8000
```

### 2. Mac App

```bash
cd mac-app

# Create Secrets.swift (gitignored)
cat > OMNIFT/Secrets.swift << 'EOF'
enum Secrets {
    static let openAIAPIKey: String = "sk-..."
}
EOF

# Generate Xcode project
xcodegen generate

# Build and run
open OMNIFT.xcodeproj
# Or: xcodebuild -project OMNIFT.xcodeproj -scheme OMNIFT build
```

### 3. Grant macOS Permissions
- System Settings > Privacy & Security:
  - Microphone
  - Input Monitoring (Fn key)
  - Accessibility (UI automation)
  - Screen Recording (Peekaboo + screen capture)

### 4. Chrome Extension (optional)
1. Open `chrome://extensions/`
2. Enable Developer mode
3. Load unpacked → select `backend/chrome-extension/`

## Training Pipeline

### Generate Training Data
```bash
cd data
export MISTRAL_API_KEY=...
python generate_dataset.py  # Generates train.jsonl + val.jsonl
python augment_speech.py     # Adds messy speech patterns
```

### Fine-Tune on Colab
```bash
cd training
# Upload to Colab and run:
python finetune.py --push-to-hub --hub-model-id your-username/omnift-ministral-8b
```

### Deploy to HF Inference Endpoint
1. Go to huggingface.co > your model > Deploy > Inference Endpoints
2. Select T4 GPU
3. Copy endpoint URL to `.env`

### Evaluate
```bash
cd eval
python evaluate.py --endpoint $HF_ENDPOINT_URL --api-key $HF_API_KEY --wandb
python visualize.py --save distribution.png
```

## W&B Dashboard

Training metrics and evaluation results are tracked on Weights & Biases:
- **Training**: Loss curves, learning rate schedule, gradient norms
- **Evaluation**: Per-action accuracy, latency, error analysis

## Tech Stack

| Component | Technology |
|-----------|------------|
| Mac App | Swift 6.0, SwiftUI, AppKit, ScreenCaptureKit |
| Backend | FastAPI, Python 3.10 |
| AI Model | Fine-tuned Ministral 8B (QLoRA, Unsloth) |
| Inference | HuggingFace Inference Endpoints |
| Transcription | OpenAI Whisper |
| Memory | sqlite-vec + SQLite FTS5 (hybrid search) |
| Embeddings | OpenAI text-embedding-3-small (512 dims) |
| Browser | Chrome Extension (CDP) + Safari (AppleScript) |
| Accessibility | Peekaboo CLI (macOS AX tree) |
| Tracking | Weights & Biases |

## Cost Comparison

| Model | Latency | Cost/command |
|-------|---------|-------------|
| Large API model (e.g. GPT-4) | ~2-5s | ~$0.02-0.05 |
| **Ministral 8B (fine-tuned)** | **~100ms** | **~$0.001** |
| GPT-4o (API) | ~1-3s | ~$0.01-0.03 |

## Team

Built during the Mistral x Weights & Biases Hackathon, February 2026.

## License

MIT
