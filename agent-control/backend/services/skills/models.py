"""Skill data model."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Skill:
    """A parsed OMNI skill."""

    # Required
    name: str
    description: str

    # Body (markdown content after frontmatter)
    body: str = ""

    # Optional metadata with defaults
    version: str = "0.1.0"
    trigger_patterns: list[str] = field(default_factory=list)
    apps: list[str] = field(default_factory=list)
    author: str = "user"
    confidence: float = 1.0
    executions: int = 0
    last_used: Optional[str] = None
    tags: list[str] = field(default_factory=list)
    status: str = "active"

    # Filesystem path to the SKILL.md file (set during discovery)
    source_path: Optional[str] = None
