"""User profile manager — read/propose/apply with explicit confirmation.

The user profile is a special always-loaded skill file at ~/omni/skills/user-profile.md.
v1 rule: NO auto-writes. All profile updates require explicit user confirmation.
Any code path that writes without confirmed=True is a bug.
"""

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger("omnift.skills.profile")

_CHARS_PER_TOKEN = 4
_PROFILE_FILENAME = "user-profile.md"

# Frontmatter pattern
_FRONTMATTER_RE = re.compile(r"\A---\s*\n.*?\n---\s*\n?(.*)", re.DOTALL)


@dataclass
class ProfileUpdate:
    """A proposed profile update. Must be confirmed before applying."""
    section: str
    entry: str
    reason: str
    applied: bool = False


class ProfileManager:
    """Read and update the user profile with explicit confirmation."""

    def __init__(self, skills_dir: Path, token_budget: int = 500):
        self.profile_path = Path(skills_dir) / _PROFILE_FILENAME
        self.token_budget = token_budget

    def read(self) -> str:
        """Read the profile body (without frontmatter). Returns empty string if missing."""
        if not self.profile_path.exists():
            return ""
        text = self.profile_path.read_text(encoding="utf-8")
        m = _FRONTMATTER_RE.match(text)
        if m:
            return m.group(1).strip()
        return text.strip()

    def build_context(self) -> str:
        """Build the always-loaded profile context for prompt injection."""
        body = self.read()
        if not body:
            return ""

        header = "## User Profile\n"
        max_chars = self.token_budget * _CHARS_PER_TOKEN
        if len(body) > max_chars:
            body = body[:max_chars].rsplit("\n", 1)[0] + "\n...(truncated)"

        return header + body + "\n"

    def propose_update(self, section: str, entry: str, reason: str) -> ProfileUpdate:
        """Create a profile update proposal. Does NOT write anything."""
        return ProfileUpdate(section=section, entry=entry, reason=reason)

    def apply_update(self, update: ProfileUpdate, confirmed: bool) -> None:
        """Apply a proposed update. Raises ValueError if not confirmed.

        This is the ONLY write path. confirmed=False is always rejected.
        """
        if not confirmed:
            raise ValueError(
                "Profile update requires explicit user confirmation. "
                "Auto-writes are not allowed in v1."
            )

        body = self.read()
        raw = self.profile_path.read_text(encoding="utf-8") if self.profile_path.exists() else ""

        # Find the section header
        section_header = f"# {update.section}"
        idx = raw.find(section_header)
        if idx == -1:
            # Append new section at end
            raw = raw.rstrip() + f"\n\n{section_header}\n- {update.entry}\n"
        else:
            # Find end of section (next # header or EOF)
            after_header = idx + len(section_header)
            next_section = raw.find("\n# ", after_header)
            if next_section == -1:
                # Append at end of file
                raw = raw.rstrip() + f"\n- {update.entry}\n"
            else:
                # Insert before next section
                insert_at = next_section
                raw = raw[:insert_at].rstrip() + f"\n- {update.entry}\n" + raw[insert_at:]

        self.profile_path.write_text(raw, encoding="utf-8")
        update.applied = True
        logger.info("Profile updated: [%s] %s", update.section, update.entry)
