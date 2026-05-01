"""
Phase 3 tests: Skill retrieval + injection into context.

Tests:
1. Format skill index (name + description) for prompt
2. Retrieve top-k skills by semantic match
3. Keyword fallback when no embeddings
4. Token budget respected — truncates if over limit
5. Full skill body loaded for matched skills
6. No skills section when nothing matches
7. Integration with context_builder output format
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.skills.models import Skill
from services.skills.retriever import SkillRetriever


def _make_skill(name: str, description: str, body: str = "## Steps\n1. Do the thing", **kwargs) -> Skill:
    return Skill(name=name, description=description, body=body, **kwargs)


@pytest.fixture
def skills():
    return [
        _make_skill(
            "morning-routine",
            "Open morning apps and arrange workspace. Triggers on morning routine, start my day.",
            "## Steps\n1. Open Safari\n2. Open Mail\n3. Arrange windows",
            trigger_patterns=["morning routine", "start my day"],
            apps=["Safari", "Mail"],
            executions=12,
            confidence=0.95,
            last_used="2026-03-09",
        ),
        _make_skill(
            "code-review",
            "Open PR in Safari, review diff, leave comments. Triggers on review PR, code review.",
            "## Steps\n1. Open GitHub PR\n2. Read diff\n3. Leave comments",
            trigger_patterns=["review PR", "code review"],
            apps=["Safari"],
            executions=5,
            confidence=0.8,
            last_used="2026-03-08",
        ),
        _make_skill(
            "quick-note",
            "Create a quick note in Apple Notes.",
            "## Steps\n1. Open Notes\n2. Create note",
            trigger_patterns=["quick note", "take a note"],
            apps=["Notes"],
            executions=3,
            confidence=0.9,
            last_used="2026-03-07",
        ),
    ]


@pytest.fixture
def retriever():
    return SkillRetriever(token_budget=2500, embed_fn=None)


@pytest.fixture
def retriever_with_embeddings():
    import hashlib

    def fake_embed(text: str) -> list[float]:
        h = hashlib.sha256(text.encode()).digest()
        return [b / 255.0 for b in h[:8]]

    return SkillRetriever(token_budget=2500, embed_fn=fake_embed)


# --- 1. Format skill index ---

def test_format_skill_index(retriever, skills):
    index = retriever.format_index(skills)
    assert "morning-routine" in index
    assert "code-review" in index
    assert "quick-note" in index
    # Index should only contain name + description, not body
    assert "## Steps" not in index


# --- 2. Retrieve by semantic match ---

def test_semantic_retrieve(retriever_with_embeddings, skills):
    results = retriever_with_embeddings.retrieve("start my morning apps", skills, top_k=2)
    assert len(results) <= 2
    # Returns Skill objects with body loaded
    assert all(isinstance(r, Skill) for r in results)


# --- 3. Keyword fallback ---

def test_keyword_fallback(retriever, skills):
    results = retriever.retrieve("morning routine", skills, top_k=2)
    assert len(results) > 0
    assert results[0].name == "morning-routine"


def test_keyword_matches_trigger_patterns(retriever, skills):
    results = retriever.retrieve("take a note", skills, top_k=2)
    assert len(results) > 0
    assert results[0].name == "quick-note"


def test_keyword_matches_description(retriever, skills):
    results = retriever.retrieve("review diff comments", skills, top_k=2)
    assert len(results) > 0
    assert results[0].name == "code-review"


# --- 4. Token budget ---

def test_token_budget_respected(skills):
    # Tiny budget that can't fit all skills
    retriever = SkillRetriever(token_budget=100, embed_fn=None)
    context = retriever.build_skills_context("morning routine", skills)
    # Should have content but be truncated
    assert len(context) < 1000  # 100 tokens ~ 400 chars max


def test_large_budget_includes_body(retriever, skills):
    context = retriever.build_skills_context("morning routine", skills)
    # With 2500 token budget, matched skill body should be included
    assert "## Steps" in context


# --- 5. No match returns empty ---

def test_no_match_returns_empty(retriever, skills):
    context = retriever.build_skills_context("fly to the moon", skills)
    assert context == ""


# --- 6. Integration format ---

def test_context_format(retriever, skills):
    context = retriever.build_skills_context("morning routine", skills)
    if context:
        assert "## Relevant Skills" in context
        # Skill index is always present when there are results
        assert "morning-routine" in context
