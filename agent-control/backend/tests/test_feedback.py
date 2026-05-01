"""
Phase 9 tests: Thumbs-down feedback loop.

Tests:
1. Record feedback in feedback table
2. GET thumbs-down returns execution summary + failure options
3. POST submit with wrong_app reduces confidence by 0.2 and creates profile proposal
4. POST submit with wrong_action reduces confidence by 0.1 and marks execution failed
5. POST submit with wrong_content marks execution failed, no confidence change
6. POST submit with ignored_preference reduces confidence by 0.1 and creates profile proposal
7. Confidence floor at 0.0 (never negative)
8. Feedback for nonexistent execution returns 404
9. SkillStore.update_confidence method works correctly
10. ExecutionLog.mark_failed retroactively updates success flag
11. Duplicate feedback for same execution is rejected
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.skills.execution_log import ExecutionLog
from services.skills.feedback_store import FeedbackStore, FailureType
from services.skills.store import SkillStore
from services.skills.models import Skill
from services.skills.profile_manager import ProfileManager
from services.skills.proposal_detector import ProposalDetector


@pytest.fixture
def tmp_dirs(tmp_path):
    skills_dir = tmp_path / "skills"
    skills_dir.mkdir()
    (skills_dir / "user-profile.md").write_text(
        "---\nname: user-profile\ndescription: test\n---\n\n"
        "# App Preferences\n\n# Vocabulary\n"
    )
    return tmp_path, skills_dir


@pytest.fixture
def exec_log(tmp_dirs):
    return ExecutionLog(db_path=tmp_dirs[0] / "exec.sqlite")


@pytest.fixture
def skill_store(tmp_dirs):
    return SkillStore(db_path=tmp_dirs[0] / "skills.sqlite", embed_fn=None)


@pytest.fixture
def profile(tmp_dirs):
    return ProfileManager(skills_dir=tmp_dirs[1])


@pytest.fixture
def detector(exec_log, profile):
    return ProposalDetector(execution_log=exec_log, profile_manager=profile)


@pytest.fixture
def feedback(tmp_dirs, exec_log, skill_store, detector):
    return FeedbackStore(
        db_path=tmp_dirs[0] / "feedback.sqlite",
        execution_log=exec_log,
        skill_store=skill_store,
        proposal_detector=detector,
    )


@pytest.fixture
def sample_execution(exec_log):
    """Record a sample execution and return its ID."""
    exec_log.record(
        transcript="open Cursor and start coding",
        actions=[
            {"action_type": "system_open", "parameters": {"app_name": "Cursor"}, "success": True},
            {"action_type": "done", "parameters": {"summary": "Opened Cursor"}, "success": True},
        ],
        summary="Opened Cursor",
        success=True,
        frontmost_app="Finder",
    )
    return exec_log.list_recent(limit=1)[0].id


@pytest.fixture
def sample_skill(skill_store):
    """Create a sample skill in the store."""
    skill = Skill(name="open-editor", description="Open code editor", confidence=0.9, status="active")
    skill_store.upsert(skill)
    return skill


# --- 1. Record feedback ---

def test_record_feedback(feedback, sample_execution):
    feedback.record(sample_execution, FailureType.WRONG_APP)
    entries = feedback.list_for_execution(sample_execution)
    assert len(entries) == 1
    assert entries[0]["failure_type"] == "wrong_app"


# --- 2. Get thumbs-down info ---

def test_thumbs_down_info(feedback, sample_execution):
    info = feedback.get_execution_info(sample_execution)
    assert info is not None
    assert info["transcript"] == "open Cursor and start coding"
    assert info["summary"] == "Opened Cursor"
    assert set(info["failure_options"]) == {"wrong_app", "wrong_action", "wrong_content", "ignored_preference"}


# --- 3. wrong_app: confidence -0.2, profile proposal ---

def test_wrong_app_signal(feedback, sample_execution, sample_skill, skill_store):
    result = feedback.submit(sample_execution, FailureType.WRONG_APP, skill_name="open-editor")

    assert result["acknowledged"]
    assert "confidence" in result["action_taken"]

    updated = skill_store.get("open-editor")
    assert updated.confidence == pytest.approx(0.7)  # 0.9 - 0.2


# --- 4. wrong_action: confidence -0.1, mark failed ---

def test_wrong_action_signal(feedback, sample_execution, sample_skill, exec_log, skill_store):
    result = feedback.submit(sample_execution, FailureType.WRONG_ACTION, skill_name="open-editor")

    assert result["acknowledged"]

    updated = skill_store.get("open-editor")
    assert updated.confidence == pytest.approx(0.8)  # 0.9 - 0.1

    entry = exec_log.get_by_id(sample_execution)
    assert entry.success is False


# --- 5. wrong_content: mark failed, no confidence change ---

def test_wrong_content_signal(feedback, sample_execution, sample_skill, exec_log, skill_store):
    result = feedback.submit(sample_execution, FailureType.WRONG_CONTENT, skill_name="open-editor")

    assert result["acknowledged"]

    updated = skill_store.get("open-editor")
    assert updated.confidence == pytest.approx(0.9)  # unchanged

    entry = exec_log.get_by_id(sample_execution)
    assert entry.success is False


# --- 6. ignored_preference: confidence -0.1, profile proposal ---

def test_ignored_preference_signal(feedback, sample_execution, sample_skill, skill_store, detector):
    result = feedback.submit(sample_execution, FailureType.IGNORED_PREFERENCE, skill_name="open-editor")

    assert result["acknowledged"]

    updated = skill_store.get("open-editor")
    assert updated.confidence == pytest.approx(0.8)  # 0.9 - 0.1

    pending = detector.list_pending()
    assert len(pending) >= 1


# --- 7. Confidence floor at 0.0 ---

def test_confidence_floor(feedback, skill_store, sample_execution):
    skill = Skill(name="low-conf", description="test", confidence=0.05, status="active")
    skill_store.upsert(skill)

    feedback.submit(sample_execution, FailureType.WRONG_APP, skill_name="low-conf")

    updated = skill_store.get("low-conf")
    assert updated.confidence == 0.0


# --- 8. Nonexistent execution ---

def test_nonexistent_execution(feedback):
    info = feedback.get_execution_info(9999)
    assert info is None


# --- 9. SkillStore.update_confidence ---

def test_update_confidence(skill_store):
    skill = Skill(name="test-skill", description="test", confidence=0.8, status="active")
    skill_store.upsert(skill)

    skill_store.update_confidence("test-skill", -0.2)
    assert skill_store.get("test-skill").confidence == pytest.approx(0.6)

    skill_store.update_confidence("test-skill", -0.7)
    assert skill_store.get("test-skill").confidence == 0.0  # floored


# --- 10. ExecutionLog.mark_failed ---

def test_mark_failed(exec_log, sample_execution):
    entry = exec_log.get_by_id(sample_execution)
    assert entry.success is True

    exec_log.mark_failed(sample_execution)

    entry = exec_log.get_by_id(sample_execution)
    assert entry.success is False


# --- 11. No duplicate feedback ---

def test_no_duplicate_feedback(feedback, sample_execution):
    feedback.record(sample_execution, FailureType.WRONG_APP)
    feedback.record(sample_execution, FailureType.WRONG_APP)

    entries = feedback.list_for_execution(sample_execution)
    assert len(entries) == 1
