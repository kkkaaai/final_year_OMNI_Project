# OMNI Memory

**Source of truth lives at `<omni-memory>/`** (its own git repo). This
folder is a read-only snapshot copied into the monorepo for reference and for
the hardware pebble to integrate against. Do NOT edit files here and expect
changes to flow back — there is no symlink and no git linkage.

Any real work on OMNI Memory happens in the external repo. If this snapshot
drifts from the source, re-sync with:

```bash
rsync -a --delete \
  --exclude='.git' --exclude='.gstack' --exclude='venv' \
  --exclude='__pycache__' --exclude='build' --exclude='.env' \
  --exclude='.DS_Store' \
  <omni-memory>/ \
  <repo>/memory/
```

## What it is

A personal knowledge wiki that captures everything about you from multiple
inputs (voice, clipboard, drag-drop, screen capture), uses Claude to turn
each capture into interlinked markdown wiki pages at `~/OMNI/`, and exposes
itself as an MCP server so an MCP-compatible LLM client can read/write the wiki as a native
tool.

## How it relates to this monorepo

OMNI Memory is one of the "brains" the `hardware/` pebble will be able to
connect to as a **channel**. The integration contract is MCP — the pebble's
companion app routes voice captures to whichever MCP server the user has
selected as their active channel.

```
[pebble] ─BLE─► [companion] ─HTTP+MCP─► [memory/backend]  ──► ~/OMNI/ wiki
                        │
                        └─────────────► [agent-control/backend] ──► Mac executors
```

Both backends speak MCP; the pebble doesn't care which one is on the other
end of the wire.

## Folder contents (from the snapshot)

```
memory/
├── backend/        — FastAPI + wiki ingestion + MCP server
├── mac-app/        — OMNIMemory Swift menu-bar app
├── dashboard/      — D3 force-directed graph of wiki pages and [[links]]
└── scripts/        — build helpers
```

## MCP tools exposed

- `omni_save` — save content to wiki
- `omni_search` — keyword search
- `omni_recall` — read a wiki page
- `omni_capture` — capture working context

## See also

- Full product docs: see this README
- Hardware integration: `hardware/README.md`
