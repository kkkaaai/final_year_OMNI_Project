"""
Phase 4 tests: User profile (manual read/write, always-loaded).

Tests:
1. Read user profile from user-profile.md
2. Return empty profile when file doesn't exist
3. Profile is always injected into context (not gated by query match)
4. Profile respects 500-token budget — truncates if over
5. Propose a profile update (detect + propose, NOT auto-write)
6. Apply a proposed update only with explicit confirmation
7. Reject auto-write attempt (any write without confirmation is a bug)
8. Profile sections: vocabulary, app preferences, communication style, habits
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.skills.profile_manager import ProfileManager, ProfileUpdate


SAMPLE_PROFILE = """\
---
name: user-profile
description: User preferences, vocabulary, and habits. Always loaded.
version: auto
---

# Vocabulary
- "the doc" = Google Docs file "Q1 Planning"
- "my repo" = ~/Projects/omni-ft

# App Preferences
- Browser: Safari
- Email: Mail.app
- Code editor: Cursor

# Communication Style
- Prefers brief confirmations
- No step-by-step narration during execution

# Habits
- Morning: Calendar, Mail, Slack (this order)

# Corrections Log
- 2026-03-05: "Don't open Chrome, I use Safari"
"""


@pytest.fixture
def profile_dir(tmp_path):
    d = tmp_path / "skills"
    d.mkdir()
    return d


@pytest.fixture
def profile_file(profile_dir):
    p = profile_dir / "user-profile.md"
    p.write_text(SAMPLE_PROFILE)
    return p


@pytest.fixture
def manager(profile_dir):
    return ProfileManager(skills_dir=profile_dir)


@pytest.fixture
def manager_with_profile(profile_dir, profile_file):
    return ProfileManager(skills_dir=profile_dir)


# --- 1. Read profile ---

def test_read_profile(manager_with_profile):
    profile = manager_with_profile.read()
    assert "Vocabulary" in profile
    assert "the doc" in profile
    assert "Safari" in profile


# --- 2. No profile file ---

def test_read_missing_profile(manager):
    profile = manager.read()
    assert profile == ""


# --- 3. Always-loaded context ---

def test_build_profile_context(manager_with_profile):
    ctx = manager_with_profile.build_context()
    assert "## User Profile" in ctx
    assert "Safari" in ctx


def test_build_context_empty_when_missing(manager):
    ctx = manager.build_context()
    assert ctx == ""


# --- 4. Token budget ---

def test_profile_token_budget():
    """Profile context is truncated when over 500 tokens."""
    profile_dir = Path("/tmp/test_profile_budget")
    profile_dir.mkdir(exist_ok=True)
    # Write a huge profile
    huge = "---\nname: user-profile\ndescription: test\n---\n\n"
    huge += "- preference line number {i}\n" * 500  # Way over 500 tokens
    (profile_dir / "user-profile.md").write_text(huge)

    mgr = ProfileManager(skills_dir=profile_dir, token_budget=500)
    ctx = mgr.build_context()
    # 500 tokens ≈ 2000 chars max
    assert len(ctx) < 2500

    # Cleanup
    import shutil
    shutil.rmtree(profile_dir)


# --- 5. Propose an update ---

def test_propose_update(manager_with_profile):
    proposal = manager_with_profile.propose_update(
        section="Vocabulary",
        entry='"the spreadsheet" = Google Sheets "Budget 2026"',
        reason="User said 'open the spreadsheet' and navigated to Budget 2026",
    )
    assert isinstance(proposal, ProfileUpdate)
    assert proposal.section == "Vocabulary"
    assert "spreadsheet" in proposal.entry
    assert not proposal.applied  # NOT applied yet


# --- 6. Apply with confirmation ---

def test_apply_confirmed_update(manager_with_profile, profile_file):
    proposal = manager_with_profile.propose_update(
        section="Vocabulary",
        entry='"the spreadsheet" = Google Sheets "Budget 2026"',
        reason="User said 'open the spreadsheet'",
    )

    manager_with_profile.apply_update(proposal, confirmed=True)

    content = profile_file.read_text()
    assert "the spreadsheet" in content
    assert proposal.applied


# --- 7. Reject auto-write ---

def test_reject_unconfirmed_update(manager_with_profile, profile_file):
    proposal = manager_with_profile.propose_update(
        section="Vocabulary",
        entry='"test" = something',
        reason="test",
    )

    with pytest.raises(ValueError, match="confirmation"):
        manager_with_profile.apply_update(proposal, confirmed=False)

    # File unchanged
    content = profile_file.read_text()
    assert '"test" = something' not in content


# --- 8. Profile sections ---

def test_profile_has_expected_sections(manager_with_profile):
    profile = manager_with_profile.read()
    assert "# Vocabulary" in profile
    assert "# App Preferences" in profile
    assert "# Communication Style" in profile
    assert "# Habits" in profile
