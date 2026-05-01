"""Proposal detector — analyzes execution logs to propose profile updates.

Detects:
- App preferences: apps opened 3+ times across sessions
- Vocabulary: repeated "the X" phrases that resolve to the same URL/app

All proposals are stored as pending. User must confirm before profile is updated.
NO auto-writes under any circumstances.
"""

import json
import logging
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from services.skills.execution_log import ExecutionLog
from services.skills.profile_manager import ProfileManager, ProfileUpdate

logger = logging.getLogger("omnift.skills.proposals")

_MIN_APP_OCCURRENCES = 3
_MIN_VOCAB_OCCURRENCES = 3


@dataclass
class PendingProposal:
    """A stored pending proposal with an ID for confirm/dismiss."""
    id: int
    section: str
    entry: str
    reason: str
    applied: bool = False
    dismissed: bool = False


class ProposalDetector:
    """Detect patterns from execution logs and propose profile updates."""

    def __init__(self, execution_log: ExecutionLog, profile_manager: ProfileManager):
        self.execution_log = execution_log
        self.profile_manager = profile_manager
        self._db_path = execution_log.db_path.parent / "proposals.sqlite"
        self._init_db()

    def _get_db(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(str(self._db_path))
        db.row_factory = sqlite3.Row
        return db

    def _init_db(self):
        db = self._get_db()
        db.execute("""
            CREATE TABLE IF NOT EXISTS proposals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                section TEXT NOT NULL,
                entry TEXT NOT NULL,
                reason TEXT NOT NULL,
                applied INTEGER NOT NULL DEFAULT 0,
                dismissed INTEGER NOT NULL DEFAULT 0
            )
        """)
        db.commit()
        db.close()

    def detect_app_preferences(self) -> list[ProfileUpdate]:
        """Detect frequently used apps from execution logs."""
        entries = self.execution_log.list_recent(limit=200)
        if not entries:
            return []

        # Count app usage across all executions
        app_counts: Counter = Counter()
        for entry in entries:
            actions = json.loads(entry.actions_json)
            for action in actions:
                params = action.get("parameters", {})
                if action.get("action_type") == "system_open" and params.get("app_name"):
                    app_counts[params["app_name"]] += 1
                elif action.get("action_type") == "system_switch" and params.get("app_name"):
                    app_counts[params["app_name"]] += 1

        # Get current profile to avoid proposing what's already there
        current_profile = self.profile_manager.read().lower()
        existing_proposals = {p.entry.lower() for p in self.list_pending()}

        proposals = []
        for app, count in app_counts.most_common():
            if count < _MIN_APP_OCCURRENCES:
                break
            if app.lower() in current_profile:
                continue
            entry = f"Frequently used: {app} ({count} times)"
            if entry.lower() in existing_proposals:
                continue
            proposals.append(ProfileUpdate(
                section="App Preferences",
                entry=entry,
                reason=f"Detected {app} used {count} times in recent tasks",
            ))

        return proposals

    def detect_vocabulary(self) -> list[ProfileUpdate]:
        """Detect repeated 'the X' patterns that resolve to the same target."""
        entries = self.execution_log.list_recent(limit=200)
        if not entries:
            return []

        # Find "the X" patterns in transcripts and their resolved targets
        pattern = re.compile(r'\bthe\s+(\w+(?:\s+\w+)?)\b', re.IGNORECASE)
        vocab_targets: dict[str, Counter] = {}  # "the spreadsheet" -> {"url1": 3, "url2": 1}

        for entry in entries:
            matches = pattern.findall(entry.transcript)
            if not matches:
                continue

            # Find the first URL or app target in actions
            actions = json.loads(entry.actions_json)
            target = None
            for action in actions:
                params = action.get("parameters", {})
                if params.get("url"):
                    target = params["url"]
                    break
                if params.get("app_name"):
                    target = params["app_name"]
                    break

            if not target:
                continue

            for match in matches:
                key = f"the {match.lower()}"
                if key not in vocab_targets:
                    vocab_targets[key] = Counter()
                vocab_targets[key][target] += 1

        current_profile = self.profile_manager.read().lower()
        existing_proposals = {p.entry.lower() for p in self.list_pending()}

        proposals = []
        for phrase, targets in vocab_targets.items():
            most_common_target, count = targets.most_common(1)[0]
            if count < _MIN_VOCAB_OCCURRENCES:
                continue
            if phrase in current_profile:
                continue
            entry = f'"{phrase}" = {most_common_target}'
            if entry.lower() in existing_proposals:
                continue
            proposals.append(ProfileUpdate(
                section="Vocabulary",
                entry=entry,
                reason=f'"{phrase}" resolved to {most_common_target} {count} times',
            ))

        return proposals

    def store_proposal(self, proposal: ProfileUpdate) -> None:
        """Store a proposal as pending. Deduplicates by entry text."""
        db = self._get_db()
        existing = db.execute(
            "SELECT id FROM proposals WHERE entry = ? AND dismissed = 0 AND applied = 0",
            (proposal.entry,)
        ).fetchone()
        if existing:
            db.close()
            return  # Already pending
        db.execute(
            "INSERT INTO proposals (section, entry, reason) VALUES (?, ?, ?)",
            (proposal.section, proposal.entry, proposal.reason),
        )
        db.commit()
        db.close()

    def list_pending(self) -> list[PendingProposal]:
        """List all pending (not applied, not dismissed) proposals."""
        db = self._get_db()
        rows = db.execute(
            "SELECT * FROM proposals WHERE applied = 0 AND dismissed = 0"
        ).fetchall()
        db.close()
        return [PendingProposal(
            id=r["id"], section=r["section"], entry=r["entry"],
            reason=r["reason"], applied=bool(r["applied"]), dismissed=bool(r["dismissed"]),
        ) for r in rows]

    def confirm(self, proposal_id: int) -> None:
        """Confirm a proposal — applies it to the profile with explicit confirmation."""
        db = self._get_db()
        row = db.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
        if not row:
            db.close()
            raise ValueError(f"Proposal {proposal_id} not found")

        update = ProfileUpdate(section=row["section"], entry=row["entry"], reason=row["reason"])
        self.profile_manager.apply_update(update, confirmed=True)

        db.execute("UPDATE proposals SET applied = 1 WHERE id = ?", (proposal_id,))
        db.commit()
        db.close()

    def dismiss(self, proposal_id: int) -> None:
        """Dismiss a proposal without writing to profile."""
        db = self._get_db()
        db.execute("UPDATE proposals SET dismissed = 1 WHERE id = ?", (proposal_id,))
        db.commit()
        db.close()
