"""Execution log — records every successful task completion for pattern detection.

Logs: transcript, action sequence, apps touched, success flag, summary.
Only successful completions are stored. Failed/cancelled tasks are skipped.
"""

import json
import logging
import os
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

logger = logging.getLogger("omnift.skills.execlog")

# Apps extracted from these action types' parameters
_APP_PARAM_KEYS = {
    "system_open": "app_name",
    "system_switch": "app_name",
    "ax_click": "app",
    "ax_focus": "app",
    "ax_read": "app",
}


def _extract_apps(actions: list[dict]) -> list[str]:
    """Extract unique app names touched during execution."""
    apps = set()
    for a in actions:
        action_type = a.get("action_type", "")
        params = a.get("parameters", {})
        key = _APP_PARAM_KEYS.get(action_type)
        if key and params.get(key):
            apps.add(params[key])
        # Browser actions imply a browser app
        if action_type.startswith("browser_"):
            apps.add("Browser")
    return sorted(apps)


@dataclass
class TaskExecution:
    """A logged task execution."""
    id: int
    transcript: str
    action_types: list[str]
    actions_json: str
    apps_touched: list[str]
    summary: str
    success: bool
    frontmost_app: str
    created_at: str


class ExecutionLog:
    """SQLite-backed log of completed task executions."""

    _DEFAULT_DB = "~/.omnift/workspace/execution_log.db"

    def __init__(self, db_path: Path | str | None = None):
        self.db_path = Path(os.path.expanduser(db_path or self._DEFAULT_DB))
        self._init_db()

    def _get_db(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(str(self.db_path))
        db.row_factory = sqlite3.Row
        return db

    def _init_db(self):
        db = self._get_db()
        db.execute("""
            CREATE TABLE IF NOT EXISTS task_executions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transcript TEXT NOT NULL,
                action_types TEXT NOT NULL,
                actions_json TEXT NOT NULL,
                apps_touched TEXT NOT NULL,
                summary TEXT NOT NULL,
                success INTEGER NOT NULL,
                frontmost_app TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        db.commit()
        db.close()

    def record(
        self,
        transcript: str,
        actions: list[dict],
        summary: str,
        success: bool,
        frontmost_app: str,
    ) -> int | None:
        """Record a task execution. Only stores successful completions.

        Returns the execution ID if recorded, None if skipped.
        """
        if not success:
            return None

        action_types = [a.get("action_type", "") for a in actions]
        apps_touched = _extract_apps(actions)
        actions_json = json.dumps(actions)
        if len(actions_json) > 64_000:
            actions_json = "[]"

        db = self._get_db()
        cursor = db.execute("""
            INSERT INTO task_executions
            (transcript, action_types, actions_json, apps_touched, summary, success, frontmost_app, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            transcript[:500],
            json.dumps(action_types),
            actions_json,
            json.dumps(apps_touched),
            summary[:1000],
            1,
            frontmost_app,
            datetime.utcnow().isoformat(),
        ))
        execution_id = cursor.lastrowid
        db.commit()
        db.close()
        logger.info("Logged execution #%d: '%s' (%d actions, apps: %s)", execution_id, transcript[:50], len(actions), apps_touched)
        return execution_id

    def _row_to_entry(self, row: sqlite3.Row) -> TaskExecution:
        return TaskExecution(
            id=row["id"],
            transcript=row["transcript"],
            action_types=json.loads(row["action_types"]),
            actions_json=row["actions_json"],
            apps_touched=json.loads(row["apps_touched"]),
            summary=row["summary"],
            success=bool(row["success"]),
            frontmost_app=row["frontmost_app"],
            created_at=row["created_at"],
        )

    def list_recent(self, limit: int = 50) -> list[TaskExecution]:
        db = self._get_db()
        rows = db.execute(
            "SELECT * FROM task_executions ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        db.close()
        return [self._row_to_entry(r) for r in rows]

    def get_by_id(self, execution_id: int) -> TaskExecution | None:
        db = self._get_db()
        row = db.execute("SELECT * FROM task_executions WHERE id = ?", (execution_id,)).fetchone()
        db.close()
        return self._row_to_entry(row) if row else None

    def mark_failed(self, execution_id: int) -> None:
        """Retroactively mark an execution as failed (e.g. from feedback)."""
        db = self._get_db()
        db.execute("UPDATE task_executions SET success = 0 WHERE id = ?", (execution_id,))
        db.commit()
        db.close()

    def list_by_date(self, start: date, end: date) -> list[TaskExecution]:
        db = self._get_db()
        rows = db.execute(
            "SELECT * FROM task_executions WHERE date(created_at) BETWEEN ? AND ? ORDER BY id DESC",
            (start.isoformat(), end.isoformat()),
        ).fetchall()
        db.close()
        return [self._row_to_entry(r) for r in rows]
