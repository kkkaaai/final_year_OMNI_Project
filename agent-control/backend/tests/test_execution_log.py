"""
Phase 5 tests: Execution logging.

Tests:
1. Log a completed task with full action sequence
2. Retrieve logs by date range
3. Extract action type sequence from a log entry
4. Extract apps touched from a log entry
5. Only successful completions are logged (not cancelled/errored)
6. Log includes transcript, actions, apps, success flag, summary
"""

import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.skills.execution_log import ExecutionLog, TaskExecution


@pytest.fixture
def log(tmp_path):
    db_path = tmp_path / "execution_log.sqlite"
    return ExecutionLog(db_path=db_path)


@pytest.fixture
def sample_actions():
    return [
        {"action_type": "system_open", "parameters": {"app_name": "Safari"}, "success": True},
        {"action_type": "browser_navigate", "parameters": {"url": "https://youtube.com"}, "success": True},
        {"action_type": "browser_fill", "parameters": {"target": "search", "value": "jazz"}, "success": True},
        {"action_type": "done", "parameters": {"summary": "Searched YouTube for jazz"}, "success": True},
    ]


# --- 1. Log a completed task ---

def test_log_task(log, sample_actions):
    log.record(
        transcript="search YouTube for jazz",
        actions=sample_actions,
        summary="Searched YouTube for jazz",
        success=True,
        frontmost_app="Finder",
    )

    entries = log.list_recent(limit=10)
    assert len(entries) == 1
    assert entries[0].transcript == "search YouTube for jazz"
    assert entries[0].success is True


# --- 2. Retrieve by date range ---

def test_retrieve_by_date(log, sample_actions):
    log.record(
        transcript="search YouTube for jazz",
        actions=sample_actions,
        summary="Done",
        success=True,
        frontmost_app="Finder",
    )

    today = date.today()
    entries = log.list_by_date(today, today)
    assert len(entries) == 1

    yesterday = today - timedelta(days=1)
    entries = log.list_by_date(yesterday, yesterday)
    assert len(entries) == 0


# --- 3. Extract action type sequence ---

def test_action_type_sequence(log, sample_actions):
    log.record(
        transcript="search YouTube for jazz",
        actions=sample_actions,
        summary="Done",
        success=True,
        frontmost_app="Finder",
    )

    entry = log.list_recent(limit=1)[0]
    assert entry.action_types == ["system_open", "browser_navigate", "browser_fill", "done"]


# --- 4. Extract apps touched ---

def test_apps_touched(log, sample_actions):
    log.record(
        transcript="search YouTube for jazz",
        actions=sample_actions,
        summary="Done",
        success=True,
        frontmost_app="Finder",
    )

    entry = log.list_recent(limit=1)[0]
    assert "Safari" in entry.apps_touched


# --- 5. Only log successful completions ---

def test_skip_failed_tasks(log):
    log.record(
        transcript="do something impossible",
        actions=[{"action_type": "system_open", "parameters": {"app_name": "FakeApp"}, "success": False}],
        summary="Failed",
        success=False,
        frontmost_app="Finder",
    )

    entries = log.list_recent(limit=10)
    assert len(entries) == 0  # Failed tasks not logged


def test_skip_cancelled_tasks(log):
    log.record(
        transcript="open Safari",
        actions=[],
        summary="Task cancelled.",
        success=False,
        frontmost_app="Finder",
    )

    entries = log.list_recent(limit=10)
    assert len(entries) == 0


# --- 6. Full entry fields ---

def test_entry_fields(log, sample_actions):
    log.record(
        transcript="search YouTube for jazz",
        actions=sample_actions,
        summary="Searched YouTube for jazz",
        success=True,
        frontmost_app="Finder",
    )

    entry = log.list_recent(limit=1)[0]
    assert isinstance(entry, TaskExecution)
    assert entry.transcript == "search YouTube for jazz"
    assert entry.summary == "Searched YouTube for jazz"
    assert entry.success is True
    assert entry.frontmost_app == "Finder"
    assert len(entry.action_types) == 4
    assert entry.created_at is not None


# --- Multiple entries ordering ---

def test_recent_ordering(log, sample_actions):
    for i in range(5):
        log.record(
            transcript=f"task {i}",
            actions=sample_actions,
            summary=f"Done {i}",
            success=True,
            frontmost_app="Finder",
        )

    entries = log.list_recent(limit=3)
    assert len(entries) == 3
    assert entries[0].transcript == "task 4"  # Most recent first
