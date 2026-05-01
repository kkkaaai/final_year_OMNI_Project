"""SKILL.md parser — YAML frontmatter + markdown body."""

import re
from pathlib import Path

import yaml

from services.skills.models import Skill


class SkillParseError(Exception):
    pass


# Match YAML frontmatter between --- delimiters
_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)", re.DOTALL)


def parse_skill_file(path: Path) -> Skill:
    """Parse a SKILL.md file into a Skill object.

    Raises SkillParseError if required fields are missing or frontmatter is absent.
    """
    text = path.read_text(encoding="utf-8")

    m = _FRONTMATTER_RE.match(text)
    if not m:
        raise SkillParseError(f"No YAML frontmatter found in {path}")

    raw_yaml, body = m.group(1), m.group(2).strip()

    try:
        meta = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as e:
        raise SkillParseError(f"Invalid YAML in {path}: {e}") from e

    if not isinstance(meta, dict):
        raise SkillParseError(f"Frontmatter must be a YAML mapping in {path}")

    if "name" not in meta:
        raise SkillParseError(f"Missing required field 'name' in {path}")
    if "description" not in meta:
        raise SkillParseError(f"Missing required field 'description' in {path}")

    # Normalize description (YAML block scalars can have trailing whitespace)
    description = meta["description"].strip() if isinstance(meta["description"], str) else str(meta["description"])

    return Skill(
        name=meta["name"],
        description=description,
        body=body,
        version=meta.get("version", "0.1.0"),
        trigger_patterns=meta.get("trigger_patterns", []),
        apps=meta.get("apps", []),
        author=meta.get("author", "user"),
        confidence=float(meta.get("confidence", 1.0)),
        executions=int(meta.get("executions", 0)),
        last_used=str(meta["last_used"]) if meta.get("last_used") else None,
        tags=meta.get("tags", []),
        status=meta.get("status", "active"),
        source_path=str(path),
    )
