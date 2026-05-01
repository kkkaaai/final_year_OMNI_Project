#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MEMORY_FILE="$ROOT_DIR/MEMORY.md"
STATE_DIR="$ROOT_DIR/.memory"
SESSIONS_DIR="$STATE_DIR/sessions"
DECISIONS_FILE="$STATE_DIR/decisions.md"
HANDOFF_FILE="$STATE_DIR/handoff.md"
TODAY="$(date +%F)"
NOW="$(date +%H:%M)"
TODAY_FILE="$SESSIONS_DIR/$TODAY.md"

usage() {
  cat <<'EOF'
Usage:
  scripts/memory.sh init
  scripts/memory.sh note "<text>"
  scripts/memory.sh decision "<text>"
  scripts/memory.sh handoff "<text>"
  scripts/memory.sh show

Commands:
  init      Create memory folders/files if missing.
  note      Append a timestamped entry to today's session log.
  decision  Append a dated decision entry.
  handoff   Overwrite handoff note with date + text.
  show      Print MEMORY.md + today's session log path.
EOF
}

ensure_layout() {
  mkdir -p "$SESSIONS_DIR"
  [[ -f "$MEMORY_FILE" ]] || cat >"$MEMORY_FILE" <<'EOF'
# OMNI-FT Engineering Memory

## Current Focus
- (update this)

## Stable Facts
- (update this)

## Open Risks
- (update this)

## Next Engineering Priorities
- (update this)
EOF

  [[ -f "$DECISIONS_FILE" ]] || cat >"$DECISIONS_FILE" <<'EOF'
# Decisions Log
EOF

  [[ -f "$HANDOFF_FILE" ]] || cat >"$HANDOFF_FILE" <<'EOF'
# Handoff
EOF
}

append_note() {
  local text="$1"
  [[ -f "$TODAY_FILE" ]] || {
    {
      echo "# Session $TODAY"
      echo
    } >"$TODAY_FILE"
  }
  echo "- [$NOW] $text" >>"$TODAY_FILE"
  echo "Appended note to $TODAY_FILE"
}

append_decision() {
  local text="$1"
  {
    echo
    echo "## $TODAY"
    echo "- $text"
  } >>"$DECISIONS_FILE"
  echo "Appended decision to $DECISIONS_FILE"
}

write_handoff() {
  local text="$1"
  {
    echo "# Handoff"
    echo
    echo "Date: $TODAY"
    echo
    echo "$text"
  } >"$HANDOFF_FILE"
  echo "Updated $HANDOFF_FILE"
}

show_memory() {
  echo "=== MEMORY.md ==="
  cat "$MEMORY_FILE"
  echo
  echo "=== Today Session File ==="
  echo "$TODAY_FILE"
  if [[ -f "$TODAY_FILE" ]]; then
    echo
    cat "$TODAY_FILE"
  fi
}

main() {
  local cmd="${1:-}"
  case "$cmd" in
    init)
      ensure_layout
      echo "Memory system initialized under $STATE_DIR"
      ;;
    note)
      ensure_layout
      [[ $# -ge 2 ]] || { echo "Missing note text"; usage; exit 1; }
      append_note "$2"
      ;;
    decision)
      ensure_layout
      [[ $# -ge 2 ]] || { echo "Missing decision text"; usage; exit 1; }
      append_decision "$2"
      ;;
    handoff)
      ensure_layout
      [[ $# -ge 2 ]] || { echo "Missing handoff text"; usage; exit 1; }
      write_handoff "$2"
      ;;
    show)
      ensure_layout
      show_memory
      ;;
    *)
      usage
      exit 1
      ;;
  esac
}

main "$@"

