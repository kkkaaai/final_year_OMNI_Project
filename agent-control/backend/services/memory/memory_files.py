"""
File-first memory system.
Markdown files are the SOURCE OF TRUTH -- the database is just a search index.

Workspace layout:
    ~/.omnift/workspace/
    ├── MEMORY.md          # Long-term: preferences, facts, identity
    ├── COMMANDS.md        # Learned successful command patterns
    └── sessions/
        └── YYYY-MM-DD.md  # Daily session logs (append-only)
"""

from pathlib import Path
from datetime import date, timedelta

from config import settings
import logging

logger = logging.getLogger("omnift.memory")


# ---------------------------------------------------------------------------
# Default templates for new workspaces
# ---------------------------------------------------------------------------

MEMORY_TEMPLATE = """# About the User

- Name: (will be learned)

# Preferences

(will learn your preferences over time)

# Work

(will be learned)

# Apps & Shortcuts

(will learn which apps you use and how)

# Relationships

(will be learned)
"""

COMMANDS_TEMPLATE = """# Learned Command Patterns

Commands that have worked well in the past.
Uses these to handle similar requests faster.

"""


# ---------------------------------------------------------------------------
# MemoryFiles
# ---------------------------------------------------------------------------

class MemoryFiles:
    """Read/write Markdown memory files. This is the source of truth."""

    def __init__(self):
        self.workspace = settings.workspace_path

    # -- Workspace setup ----------------------------------------------------

    def ensure_workspace(self):
        """Create workspace directories and default files if they don't exist."""
        (self.workspace / "sessions").mkdir(parents=True, exist_ok=True)
        (self.workspace / "memory").mkdir(parents=True, exist_ok=True)

        memory_path = self.workspace / "MEMORY.md"
        if not memory_path.exists():
            memory_path.write_text(MEMORY_TEMPLATE)
            logger.info(f"Created {memory_path}")

        commands_path = self.workspace / "COMMANDS.md"
        if not commands_path.exists():
            commands_path.write_text(COMMANDS_TEMPLATE)
            logger.info(f"Created {commands_path}")

    # -- Read ---------------------------------------------------------------

    def read_memory(self) -> str:
        """Read the full long-term memory file."""
        path = self.workspace / "MEMORY.md"
        return path.read_text() if path.exists() else ""

    def read_commands(self) -> str:
        """Read learned command patterns."""
        path = self.workspace / "COMMANDS.md"
        return path.read_text() if path.exists() else ""

    def read_today_session(self) -> str:
        """Read today's session log."""
        path = self.workspace / "sessions" / f"{date.today()}.md"
        return path.read_text() if path.exists() else ""

    def read_yesterday_session(self) -> str:
        """Read yesterday's session log for recent context."""
        yesterday = date.today() - timedelta(days=1)
        path = self.workspace / "sessions" / f"{yesterday}.md"
        return path.read_text() if path.exists() else ""

    def list_session_files(self) -> list[str]:
        """List all session log file dates, newest first."""
        sessions_dir = self.workspace / "sessions"
        if sessions_dir.exists():
            return sorted(
                [f.stem for f in sessions_dir.glob("*.md")],
                reverse=True,
            )
        return []

    # -- Write --------------------------------------------------------------

    def write_memory(self, content: str):
        """Overwrite the entire MEMORY.md file. Use with care."""
        path = self.workspace / "MEMORY.md"
        path.write_text(content)
        logger.info("Updated MEMORY.md")

    def append_session(self, entry: str):
        """Append an entry to today's session log."""
        path = self.workspace / "sessions" / f"{date.today()}.md"
        if not path.exists():
            header = f"# Session -- {date.today().strftime('%B %d, %Y')}\n\n"
            path.write_text(header)

        with open(path, "a") as f:
            f.write(entry + "\n\n")
        logger.info(f"Appended to session {date.today()}")

    def append_command_pattern(self, pattern: str):
        """Record a successful command pattern."""
        with open(self.workspace / "COMMANDS.md", "a") as f:
            f.write(pattern + "\n\n")
        logger.info("Appended command pattern")

    # -- Helpers ------------------------------------------------------------

    def get_memory_for_update(self) -> str:
        """Return current MEMORY.md content so the LLM can decide what to update."""
        return self.read_memory()
