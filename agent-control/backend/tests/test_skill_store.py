"""
Phase 1 tests: SKILL.md parser + SQLite store.

Tests:
1. Parse valid SKILL.md with all frontmatter fields
2. Parse SKILL.md with only required fields (name + description)
3. Reject SKILL.md missing required fields
4. Store and retrieve a skill by name
5. List all skills
6. Update skill metadata (executions, last_used)
7. Search skills by semantic similarity (with embeddings)
8. Search skills by keyword fallback (without embeddings)
9. Archive a skill (status → deprecated, moved to .archive/)
10. Three-tier directory discovery (workspace > user > bundled)
"""

import os
import shutil
import sqlite3
import tempfile
from datetime import date
from pathlib import Path

import pytest

# Adjust path so backend modules are importable
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.skills.parser import parse_skill_file, SkillParseError
from services.skills.store import SkillStore
from services.skills.models import Skill


@pytest.fixture
def tmp_skills_dir(tmp_path):
    """Create a temporary skills directory with sample skills."""
    skills_dir = tmp_path / "skills"
    skills_dir.mkdir()
    return skills_dir


@pytest.fixture
def sample_skill_md():
    return """\
---
name: morning-routine
description: >
  Open morning apps and arrange workspace. Triggers on
  "morning routine", "start my day".
version: 1.0.0
trigger_patterns:
  - "morning routine"
  - "start my day"
apps:
  - Safari
  - Mail
author: user
confidence: 0.95
executions: 12
last_used: "2026-03-09"
tags:
  - routine
  - workspace
status: active
---

# Morning Routine

## Steps
1. Open Safari and navigate to calendar.google.com
2. Open Mail.app
3. Arrange: Safari left half, Mail right half

## Preferences
- Always open Safari first
"""


@pytest.fixture
def minimal_skill_md():
    return """\
---
name: quick-note
description: Create a quick note in Apple Notes.
---

# Quick Note

## Steps
1. Open Apple Notes
2. Create new note with dictated content
"""


@pytest.fixture
def store(tmp_path):
    """Create a SkillStore with a temporary database."""
    db_path = tmp_path / "skills.sqlite"
    return SkillStore(db_path=db_path, embed_fn=None)


@pytest.fixture
def store_with_embeddings(tmp_path):
    """Create a SkillStore with a fake embedding function."""
    db_path = tmp_path / "skills.sqlite"

    def fake_embed(text: str) -> list[float]:
        # Deterministic fake embedding: hash-based, 8 dimensions
        import hashlib
        h = hashlib.sha256(text.encode()).digest()
        return [b / 255.0 for b in h[:8]]

    return SkillStore(db_path=db_path, embed_fn=fake_embed)


# --- 1. Parse valid SKILL.md ---

def test_parse_full_skill(tmp_skills_dir, sample_skill_md):
    skill_dir = tmp_skills_dir / "morning-routine"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(sample_skill_md)

    skill = parse_skill_file(skill_dir / "SKILL.md")

    assert skill.name == "morning-routine"
    assert "morning apps" in skill.description
    assert skill.version == "1.0.0"
    assert skill.trigger_patterns == ["morning routine", "start my day"]
    assert skill.apps == ["Safari", "Mail"]
    assert skill.author == "user"
    assert skill.confidence == 0.95
    assert skill.executions == 12
    assert skill.tags == ["routine", "workspace"]
    assert skill.status == "active"
    assert "## Steps" in skill.body


# --- 2. Parse minimal SKILL.md ---

def test_parse_minimal_skill(tmp_skills_dir, minimal_skill_md):
    skill_dir = tmp_skills_dir / "quick-note"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(minimal_skill_md)

    skill = parse_skill_file(skill_dir / "SKILL.md")

    assert skill.name == "quick-note"
    assert skill.description == "Create a quick note in Apple Notes."
    assert skill.version == "0.1.0"  # default
    assert skill.trigger_patterns == []
    assert skill.apps == []
    assert skill.author == "user"  # default
    assert skill.confidence == 1.0  # default for user-authored
    assert skill.executions == 0
    assert skill.status == "active"  # default


# --- 3. Reject malformed SKILL.md ---

def test_parse_missing_name(tmp_skills_dir):
    skill_dir = tmp_skills_dir / "bad-skill"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text("---\ndescription: test\n---\n# Bad")

    with pytest.raises(SkillParseError, match="name"):
        parse_skill_file(skill_dir / "SKILL.md")


def test_parse_missing_description(tmp_skills_dir):
    skill_dir = tmp_skills_dir / "bad-skill"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text("---\nname: bad\n---\n# Bad")

    with pytest.raises(SkillParseError, match="description"):
        parse_skill_file(skill_dir / "SKILL.md")


def test_parse_no_frontmatter(tmp_skills_dir):
    skill_dir = tmp_skills_dir / "bad-skill"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text("# Just markdown\nNo frontmatter here.")

    with pytest.raises(SkillParseError, match="frontmatter"):
        parse_skill_file(skill_dir / "SKILL.md")


# --- 4. Store and retrieve ---

def test_store_and_get(store, tmp_skills_dir, sample_skill_md):
    skill_dir = tmp_skills_dir / "morning-routine"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(sample_skill_md)

    skill = parse_skill_file(skill_dir / "SKILL.md")
    store.upsert(skill)

    retrieved = store.get("morning-routine")
    assert retrieved is not None
    assert retrieved.name == "morning-routine"
    assert retrieved.executions == 12
    assert retrieved.confidence == 0.95


# --- 5. List all skills ---

def test_list_skills(store, tmp_skills_dir, sample_skill_md, minimal_skill_md):
    for name, content in [("morning-routine", sample_skill_md), ("quick-note", minimal_skill_md)]:
        skill_dir = tmp_skills_dir / name
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text(content)
        store.upsert(parse_skill_file(skill_dir / "SKILL.md"))

    skills = store.list_all()
    assert len(skills) == 2
    names = {s.name for s in skills}
    assert names == {"morning-routine", "quick-note"}


# --- 6. Update metadata ---

def test_update_metadata(store, tmp_skills_dir, sample_skill_md):
    skill_dir = tmp_skills_dir / "morning-routine"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(sample_skill_md)

    skill = parse_skill_file(skill_dir / "SKILL.md")
    store.upsert(skill)

    store.record_execution("morning-routine", success=True)

    updated = store.get("morning-routine")
    assert updated.executions == 13  # was 12
    assert updated.last_used is not None


# --- 7. Semantic search (with embeddings) ---

def test_semantic_search(store_with_embeddings, tmp_skills_dir, sample_skill_md, minimal_skill_md):
    for name, content in [("morning-routine", sample_skill_md), ("quick-note", minimal_skill_md)]:
        skill_dir = tmp_skills_dir / name
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text(content)
        store_with_embeddings.upsert(parse_skill_file(skill_dir / "SKILL.md"))

    results = store_with_embeddings.search("open my morning apps", top_k=2)
    assert len(results) > 0
    # With fake embeddings we just verify the search returns results and scores
    assert all(hasattr(r, "name") for r in results)


# --- 8. Keyword fallback search ---

def test_keyword_search(store, tmp_skills_dir, sample_skill_md, minimal_skill_md):
    for name, content in [("morning-routine", sample_skill_md), ("quick-note", minimal_skill_md)]:
        skill_dir = tmp_skills_dir / name
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text(content)
        store.upsert(parse_skill_file(skill_dir / "SKILL.md"))

    # Keyword match on trigger_patterns
    results = store.search("morning routine", top_k=2)
    assert len(results) > 0
    assert results[0].name == "morning-routine"


# --- 9. Archive a skill ---

def test_archive_skill(store, tmp_skills_dir, sample_skill_md):
    skill_dir = tmp_skills_dir / "morning-routine"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(sample_skill_md)

    skill = parse_skill_file(skill_dir / "SKILL.md")
    skill.source_path = str(skill_dir / "SKILL.md")
    store.upsert(skill)

    archive_dir = tmp_skills_dir / ".archive"
    store.archive("morning-routine", skills_dir=tmp_skills_dir, archive_dir=archive_dir)

    # Skill status updated in DB
    archived = store.get("morning-routine")
    assert archived.status == "deprecated"

    # File moved to .archive/
    assert (archive_dir / "morning-routine" / "SKILL.md").exists()
    assert not (skill_dir / "SKILL.md").exists()


# --- 10. Directory discovery ---

def test_discover_skills(tmp_path):
    """Skills discovered from multiple directories with correct precedence."""
    bundled = tmp_path / "bundled"
    user = tmp_path / "user"
    workspace = tmp_path / "workspace"

    for d in [bundled, user, workspace]:
        d.mkdir()

    # Same skill in bundled and workspace — workspace should win
    for parent, desc in [(bundled, "bundled version"), (workspace, "workspace version")]:
        skill_dir = parent / "shared-skill"
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text(
            f"---\nname: shared-skill\ndescription: {desc}\n---\n# Shared"
        )

    # Unique skill only in user
    unique_dir = user / "unique-skill"
    unique_dir.mkdir()
    (unique_dir / "SKILL.md").write_text(
        "---\nname: unique-skill\ndescription: Only in user dir\n---\n# Unique"
    )

    from services.skills.store import discover_skill_files
    discovered = discover_skill_files([bundled, user, workspace])

    assert len(discovered) == 2
    # workspace version wins over bundled
    shared = [d for d in discovered if d.name == "shared-skill"][0]
    assert "workspace version" in shared.description
