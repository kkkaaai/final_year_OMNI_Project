"""Feedback store — thumbs-down signals with immediate confidence and profile updates.

Flow:
1. User taps thumbs-down on task result card
2. GET thumbs-down/{execution_id} → returns summary + failure options
3. POST submit/{execution_id} with failure_type → applies immediate signals

Failure types and their signals:
- wrong_app:          confidence -= 0.2, profile proposal
- wrong_action:       confidence -= 0.1, mark execution failed
- wrong_content:      mark execution failed (weak signal, no confidence change)
- ignored_preference: confidence -= 0.1, profile proposal
"""

import logging
import sqlite3
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional

from services.skills.execution_log import ExecutionLog
from services.skills.profile_manager import ProfileUpdate
from services.skills.proposal_detector import ProposalDetector
from services.skills.store import SkillStore

logger = logging.getLogger("omnift.skills.feedback")

_FAILURE_OPTIONS = ["wrong_app", "wrong_action", "wrong_content", "ignored_preference"]


class FailureType(str, Enum):
    WRONG_APP = "wrong_app"
    WRONG_ACTION = "wrong_action"
    WRONG_CONTENT = "wrong_content"
    IGNORED_PREFERENCE = "ignored_preference"


# Confidence deltas per failure type
_CONFIDENCE_DELTAS: dict[FailureType, float] = {
    FailureType.WRONG_APP: -0.2,
    FailureType.WRONG_ACTION: -0.1,
    FailureType.WRONG_CONTENT: 0.0,
    FailureType.IGNORED_PREFERENCE: -0.1,
}

# Which failure types mark the execution as retroactively failed
_MARKS_FAILED = {FailureType.WRONG_ACTION, FailureType.WRONG_CONTENT}

# Which failure types create a profile proposal
_CREATES_PROPOSAL = {FailureType.WRONG_APP, FailureType.IGNORED_PREFERENCE}


class FeedbackStore:
    """Store and process thumbs-down feedback."""

    def __init__(
        self,
        db_path: Path,
        execution_log: ExecutionLog,
        skill_store: Optional[SkillStore] = None,
        proposal_detector: Optional[ProposalDetector] = None,
    ):
        self.db_path = Path(db_path)
        self.execution_log = execution_log
        self.skill_store = skill_store
        self.proposal_detector = proposal_detector
        self._init_db()

    def _get_db(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(str(self.db_path))
        db.row_factory = sqlite3.Row
        return db

    def _init_db(self):
        db = self._get_db()
        db.execute("""
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                execution_id INTEGER NOT NULL,
                failure_type TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        db.commit()
        db.close()

    def get_execution_info(self, execution_id: int) -> Optional[dict]:
        """Get execution summary and failure options for thumbs-down UI."""
        entry = self.execution_log.get_by_id(execution_id)
        if not entry:
            return None
        return {
            "execution_id": entry.id,
            "transcript": entry.transcript,
            "summary": entry.summary,
            "failure_options": _FAILURE_OPTIONS,
        }

    def record(self, execution_id: int, failure_type: FailureType) -> None:
        """Record feedback. Deduplicates by execution_id + failure_type."""
        db = self._get_db()
        existing = db.execute(
            "SELECT id FROM feedback WHERE execution_id = ? AND failure_type = ?",
            (execution_id, failure_type.value),
        ).fetchone()
        if existing:
            db.close()
            return
        db.execute(
            "INSERT INTO feedback (execution_id, failure_type, created_at) VALUES (?, ?, ?)",
            (execution_id, failure_type.value, datetime.utcnow().isoformat()),
        )
        db.commit()
        db.close()

    def list_for_execution(self, execution_id: int) -> list[dict]:
        db = self._get_db()
        rows = db.execute(
            "SELECT * FROM feedback WHERE execution_id = ?", (execution_id,)
        ).fetchall()
        db.close()
        return [dict(r) for r in rows]

    def submit(
        self,
        execution_id: int,
        failure_type: FailureType,
        skill_name: Optional[str] = None,
    ) -> dict:
        """Process a feedback submission with immediate signals."""
        entry = self.execution_log.get_by_id(execution_id)
        if not entry:
            return {"acknowledged": False, "action_taken": "Execution not found"}

        self.record(execution_id, failure_type)
        actions_taken = []

        # Apply confidence delta (only if skill exists)
        delta = _CONFIDENCE_DELTAS[failure_type]
        if delta != 0.0 and skill_name and self.skill_store:
            if self.skill_store.get(skill_name):
                self.skill_store.update_confidence(skill_name, delta)
                actions_taken.append(f"confidence {delta:+.1f} on {skill_name}")
            else:
                logger.warning("Feedback skill_name '%s' not found, skipping confidence update", skill_name)

        # Mark execution as failed
        if failure_type in _MARKS_FAILED:
            self.execution_log.mark_failed(execution_id)
            actions_taken.append("marked execution as failed")

        # Create profile proposal (sanitize transcript to prevent prompt injection)
        if failure_type in _CREATES_PROPOSAL and self.proposal_detector:
            safe_transcript = entry.transcript.replace("\n", " ").replace("\r", "")[:200]
            reason_map = {
                FailureType.WRONG_APP: f"User reported wrong app for: {safe_transcript}",
                FailureType.IGNORED_PREFERENCE: f"User preference ignored during: {safe_transcript}",
            }
            proposal = ProfileUpdate(
                section="App Preferences" if failure_type == FailureType.WRONG_APP else "Corrections Log",
                entry=f"Feedback on \"{safe_transcript}\": {failure_type.value}",
                reason=reason_map.get(failure_type, f"Feedback: {failure_type.value}"),
            )
            self.proposal_detector.store_proposal(proposal)
            actions_taken.append("created profile proposal")

        return {
            "acknowledged": True,
            "action_taken": "; ".join(actions_taken) if actions_taken else "feedback recorded",
        }
