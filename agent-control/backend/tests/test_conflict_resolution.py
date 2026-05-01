"""
Phase 6 tests: Conflict resolution scoring.

Formula: executions × confidence × recency_decay
recency_decay = 0.95 ^ days_since_last_used

Tests:
1. Score calculation matches exact formula
2. More recent skill ranks higher than stale skill (same executions/confidence)
3. More executions ranks higher (same recency/confidence)
4. Higher confidence ranks higher (same executions/recency)
5. Never-used skill (last_used=None) gets max decay penalty
6. Retriever uses conflict resolution to break ties
7. Skill used today has decay=1.0
"""

import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.skills.models import Skill
from services.skills.retriever import SkillRetriever, conflict_score


def _make_skill(name, executions=5, confidence=0.9, last_used=None, **kwargs):
    return Skill(
        name=name,
        description=kwargs.get("description", f"Skill {name}"),
        executions=executions,
        confidence=confidence,
        last_used=last_used,
        status="active",
        **{k: v for k, v in kwargs.items() if k != "description"},
    )


# --- 1. Exact formula ---

def test_score_exact_formula():
    today = date(2026, 3, 11)
    skill = _make_skill("test", executions=10, confidence=0.8, last_used="2026-03-06")
    # 5 days ago -> 0.95^5 = 0.7737809375
    expected = 10 * 0.8 * (0.95 ** 5)
    score = conflict_score(skill, today)
    assert abs(score - expected) < 0.0001


# --- 2. Recency wins ---

def test_recent_beats_stale():
    today = date(2026, 3, 11)
    recent = _make_skill("recent", executions=5, confidence=0.9, last_used="2026-03-10")
    stale = _make_skill("stale", executions=5, confidence=0.9, last_used="2026-02-11")

    assert conflict_score(recent, today) > conflict_score(stale, today)


# --- 3. More executions wins ---

def test_more_executions_wins():
    today = date(2026, 3, 11)
    many = _make_skill("many", executions=20, confidence=0.9, last_used="2026-03-10")
    few = _make_skill("few", executions=3, confidence=0.9, last_used="2026-03-10")

    assert conflict_score(many, today) > conflict_score(few, today)


# --- 4. Higher confidence wins ---

def test_higher_confidence_wins():
    today = date(2026, 3, 11)
    high = _make_skill("high", executions=5, confidence=0.95, last_used="2026-03-10")
    low = _make_skill("low", executions=5, confidence=0.5, last_used="2026-03-10")

    assert conflict_score(high, today) > conflict_score(low, today)


# --- 5. Never-used skill penalty ---

def test_never_used_max_penalty():
    today = date(2026, 3, 11)
    never = _make_skill("never", executions=5, confidence=0.9, last_used=None)
    recent = _make_skill("recent", executions=5, confidence=0.9, last_used="2026-03-10")

    score_never = conflict_score(never, today)
    score_recent = conflict_score(recent, today)
    assert score_never < score_recent
    # Never-used gets 0.95^30 decay (30 day penalty)
    expected = 5 * 0.9 * (0.95 ** 30)
    assert abs(score_never - expected) < 0.0001


# --- 6. Retriever uses conflict resolution ---

def test_retriever_tiebreaker():
    """When two skills match equally by keyword, conflict score breaks the tie."""
    skills = [
        _make_skill(
            "skill-a",
            description="open morning apps and start the day",
            executions=3, confidence=0.7, last_used="2026-02-15",
            trigger_patterns=["morning routine"],
        ),
        _make_skill(
            "skill-b",
            description="open morning apps and arrange workspace",
            executions=12, confidence=0.95, last_used="2026-03-10",
            trigger_patterns=["morning routine"],
        ),
    ]

    retriever = SkillRetriever(token_budget=2500, embed_fn=None)
    results = retriever.retrieve("morning routine", skills, top_k=2)

    assert len(results) == 2
    # skill-b should rank first (more executions, higher confidence, more recent)
    assert results[0].name == "skill-b"


# --- 7. Today has decay=1.0 ---

def test_today_no_decay():
    today = date(2026, 3, 11)
    skill = _make_skill("today", executions=10, confidence=1.0, last_used="2026-03-11")
    expected = 10 * 1.0 * 1.0  # 0.95^0 = 1.0
    assert conflict_score(skill, today) == expected
