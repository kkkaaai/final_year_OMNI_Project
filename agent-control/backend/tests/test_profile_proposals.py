"""
Phase 7 tests: Auto-profile proposals (detect + propose, user approves).

Tests:
1. Detect app preference from repeated execution logs
2. Detect vocabulary from repeated "the X" patterns
3. No proposal when pattern count is below threshold
4. Store proposal in pending state
5. Confirm proposal writes to profile
6. Dismiss proposal without writing
7. No duplicate proposals for the same pattern
8. List pending proposals via API-compatible method
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.skills.execution_log import ExecutionLog, TaskExecution
from services.skills.profile_manager import ProfileManager
from services.skills.proposal_detector import ProposalDetector


@pytest.fixture
def tmp_dirs(tmp_path):
    db_path = tmp_path / "exec.sqlite"
    skills_dir = tmp_path / "skills"
    skills_dir.mkdir()
    # Create a minimal user-profile.md
    (skills_dir / "user-profile.md").write_text(
        "---\nname: user-profile\ndescription: test\n---\n\n"
        "# App Preferences\n- Browser: Safari\n\n"
        "# Vocabulary\n\n"
        "# Communication Style\n\n"
        "# Habits\n"
    )
    return db_path, skills_dir


@pytest.fixture
def log(tmp_dirs):
    return ExecutionLog(db_path=tmp_dirs[0])


@pytest.fixture
def profile(tmp_dirs):
    return ProfileManager(skills_dir=tmp_dirs[1])


@pytest.fixture
def detector(log, profile):
    return ProposalDetector(execution_log=log, profile_manager=profile)


def _record_app_usage(log, app_name, n=5):
    """Record n successful tasks that open the same app."""
    for i in range(n):
        log.record(
            transcript=f"do something {i}",
            actions=[
                {"action_type": "system_open", "parameters": {"app_name": app_name}, "success": True},
                {"action_type": "done", "parameters": {"summary": "Done"}, "success": True},
            ],
            summary="Done",
            success=True,
            frontmost_app="Finder",
        )


# --- 1. Detect app preference ---

def test_detect_app_preference(detector, log):
    _record_app_usage(log, "Cursor", n=5)
    proposals = detector.detect_app_preferences()
    assert len(proposals) >= 1
    assert any("Cursor" in p.entry for p in proposals)
    assert all(p.section == "App Preferences" for p in proposals)


# --- 2. Detect vocabulary ---

def test_detect_vocabulary(detector, log):
    for i in range(5):
        log.record(
            transcript="open the spreadsheet",
            actions=[
                {"action_type": "system_open_url", "parameters": {"url": "https://docs.google.com/spreadsheets/d/abc"}, "success": True},
                {"action_type": "done", "parameters": {"summary": "Opened spreadsheet"}, "success": True},
            ],
            summary="Opened spreadsheet",
            success=True,
            frontmost_app="Finder",
        )
    proposals = detector.detect_vocabulary()
    assert len(proposals) >= 1
    assert any("spreadsheet" in p.entry.lower() for p in proposals)


# --- 3. Below threshold = no proposal ---

def test_below_threshold_no_proposal(detector, log):
    _record_app_usage(log, "Cursor", n=2)  # Below default threshold of 3
    proposals = detector.detect_app_preferences()
    assert len(proposals) == 0


# --- 4. Store pending proposal ---

def test_store_pending(detector, log):
    _record_app_usage(log, "Cursor", n=5)
    proposals = detector.detect_app_preferences()
    for p in proposals:
        detector.store_proposal(p)

    pending = detector.list_pending()
    assert len(pending) >= 1
    assert all(not p.applied for p in pending)


# --- 5. Confirm writes to profile ---

def test_confirm_writes(detector, log, profile, tmp_dirs):
    _record_app_usage(log, "Cursor", n=5)
    proposals = detector.detect_app_preferences()
    detector.store_proposal(proposals[0])

    pending = detector.list_pending()
    detector.confirm(pending[0].id)

    # Profile should be updated
    content = (tmp_dirs[1] / "user-profile.md").read_text()
    assert "Cursor" in content


# --- 6. Dismiss without writing ---

def test_dismiss(detector, log, profile, tmp_dirs):
    _record_app_usage(log, "Cursor", n=5)
    proposals = detector.detect_app_preferences()
    detector.store_proposal(proposals[0])

    pending = detector.list_pending()
    detector.dismiss(pending[0].id)

    # No more pending
    assert len(detector.list_pending()) == 0
    # Profile NOT updated with this proposal's entry
    content = (tmp_dirs[1] / "user-profile.md").read_text()
    # The original "Safari" is there but no new Cursor line added
    assert content.count("Cursor") == 0 or "Code editor: Cursor" not in content


# --- 7. No duplicate proposals ---

def test_no_duplicates(detector, log):
    _record_app_usage(log, "Cursor", n=5)

    proposals1 = detector.detect_app_preferences()
    for p in proposals1:
        detector.store_proposal(p)

    # Detect again — should not create duplicates
    proposals2 = detector.detect_app_preferences()
    for p in proposals2:
        detector.store_proposal(p)

    pending = detector.list_pending()
    cursor_proposals = [p for p in pending if "Cursor" in p.entry]
    assert len(cursor_proposals) == 1


# --- 8. List pending ---

def test_list_pending_format(detector, log):
    _record_app_usage(log, "Cursor", n=5)
    _record_app_usage(log, "kitty", n=5)
    proposals = detector.detect_app_preferences()
    for p in proposals:
        detector.store_proposal(p)

    pending = detector.list_pending()
    assert all(hasattr(p, "id") for p in pending)
    assert all(hasattr(p, "section") for p in pending)
    assert all(hasattr(p, "entry") for p in pending)
    assert all(hasattr(p, "reason") for p in pending)
