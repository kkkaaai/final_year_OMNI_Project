"""Skill retrieval — semantic + keyword matching with token budgeting."""

import logging
import math
from datetime import date
from typing import Callable, Optional

from services.skills.models import Skill

logger = logging.getLogger("omnift.skills")

# Approximate tokens per character (conservative estimate for English text)
_CHARS_PER_TOKEN = 4


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // _CHARS_PER_TOKEN)


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _keyword_score(query: str, skill: Skill) -> float:
    """Score a skill against a query using keyword overlap."""
    query_words = set(query.lower().split())
    if not query_words:
        return 0.0

    # Check trigger patterns first (highest signal)
    for pattern in skill.trigger_patterns:
        pattern_words = set(pattern.lower().split())
        overlap = len(query_words & pattern_words)
        if overlap == len(pattern_words):
            return 1.0  # Full pattern match
        if overlap > 0:
            return 0.5 + 0.5 * (overlap / max(len(pattern_words), 1))

    # Fall back to description match
    desc_words = set(skill.description.lower().split())
    overlap = len(query_words & desc_words)
    if overlap == 0:
        return 0.0
    return overlap / max(len(query_words), 1) * 0.6  # Cap at 0.6 for description-only


_RECENCY_BASE = 0.95
_NEVER_USED_PENALTY_DAYS = 30


def conflict_score(skill: Skill, today: date | None = None) -> float:
    """Tiebreaker score: executions × confidence × 0.95^days_since_last_used.

    Skills never used get a 30-day penalty. Implement exactly per build rules.
    """
    today = today or date.today()

    if skill.last_used:
        last = date.fromisoformat(skill.last_used)
        days = max(0, (today - last).days)
    else:
        days = _NEVER_USED_PENALTY_DAYS

    recency_decay = _RECENCY_BASE ** days
    return skill.executions * skill.confidence * recency_decay


class SkillRetriever:
    """Retrieve and format skills for prompt injection."""

    def __init__(
        self,
        token_budget: int = 2500,
        embed_fn: Optional[Callable[[str], list[float]]] = None,
    ):
        self.token_budget = token_budget
        self.embed_fn = embed_fn

    def format_index(self, skills: list[Skill]) -> str:
        """Format skill index: name + description only (~30 tokens each)."""
        lines = []
        for s in skills:
            if s.status in ("active", "confirmed"):
                lines.append(f"- {s.name}: {s.description}")
        return "\n".join(lines)

    def retrieve(
        self,
        query: str,
        skills: list[Skill],
        top_k: int = 2,
    ) -> list[Skill]:
        """Retrieve top-k skills matching the query."""
        if not skills or not query.strip():
            return []

        scored: list[tuple[float, Skill]] = []

        if self.embed_fn is not None:
            scored = self._semantic_rank(query, skills)
        if not scored:
            scored = self._keyword_rank(query, skills)

        # Filter to positive scores, sort by relevance then conflict score as tiebreaker
        scored = [(score, s) for score, s in scored if score > 0.1]
        today = date.today()
        scored.sort(key=lambda x: (x[0], conflict_score(x[1], today)), reverse=True)
        return [s for _, s in scored[:top_k]]

    def _semantic_rank(self, query: str, skills: list[Skill]) -> list[tuple[float, Skill]]:
        try:
            query_vec = self.embed_fn(query)
            if not query_vec:
                return []
        except Exception:
            return []

        results = []
        for skill in skills:
            if skill.status not in ("active", "confirmed"):
                continue
            try:
                skill_vec = self.embed_fn(skill.description)
                if skill_vec:
                    sim = _cosine_similarity(query_vec, skill_vec)
                    results.append((sim, skill))
            except Exception:
                continue
        return results

    def _keyword_rank(self, query: str, skills: list[Skill]) -> list[tuple[float, Skill]]:
        results = []
        for skill in skills:
            if skill.status not in ("active", "confirmed"):
                continue
            score = _keyword_score(query, skill)
            if score > 0:
                results.append((score, skill))
        return results

    def build_skills_context(
        self,
        query: str,
        skills: list[Skill],
        top_k: int = 2,
    ) -> str:
        """Build the full skills context block for prompt injection.

        Returns empty string if no skills match. Respects token budget.
        """
        matched = self.retrieve(query, skills, top_k=top_k)
        if not matched:
            return ""

        tokens_used = 0
        header = "## Relevant Skills\n"
        tokens_used += _estimate_tokens(header)

        # Always include the skill index for matched skills
        index_lines = []
        for s in matched:
            line = f"- {s.name}: {s.description}\n"
            line_tokens = _estimate_tokens(line)
            if tokens_used + line_tokens > self.token_budget:
                break
            index_lines.append(line)
            tokens_used += line_tokens

        if not index_lines:
            return ""

        # Try to include full body of matched skills within budget
        body_blocks = []
        for s in matched:
            if not s.body:
                continue
            block = f"\n### {s.name}\n{s.body}\n"
            block_tokens = _estimate_tokens(block)
            if tokens_used + block_tokens > self.token_budget:
                # Try truncated body
                remaining_tokens = self.token_budget - tokens_used
                if remaining_tokens > 50:  # Only include if meaningful
                    max_chars = remaining_tokens * _CHARS_PER_TOKEN
                    truncated = s.body[:max_chars].rsplit("\n", 1)[0]  # Break at line
                    block = f"\n### {s.name}\n{truncated}\n...(truncated)\n"
                    body_blocks.append(block)
                    tokens_used += _estimate_tokens(block)
                break
            body_blocks.append(block)
            tokens_used += block_tokens

        return header + "".join(index_lines) + "".join(body_blocks)
