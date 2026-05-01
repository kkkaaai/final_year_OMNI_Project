"""Wiki store — filesystem-backed knowledge base.

Replaces the SQLite GraphStore. All knowledge lives as markdown files
in ~/OMNI/ with YAML frontmatter. The user owns these files directly.
"""

import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import yaml

from config import settings

logger = logging.getLogger("omnimemory.wiki")

# Minimal stopword set for search tokenization. Kept tight on purpose so that
# meaningful query terms ("project", "Sarah") survive — only filters the most
# common natural-language scaffolding.
_SEARCH_STOPWORDS = {
    "what", "are", "the", "i", "have", "do", "is", "a", "an", "of",
    "in", "on", "for", "to", "my", "me", "with", "and", "or", "that",
    "this", "how", "who", "where", "when", "why",
}

# Page type -> subdirectory mapping
PAGE_DIRS = {
    "person": "people",
    "place": "places",
    "concept": "concepts",
    "project": "projects",
    "event": "events",
    "topic": "topics",
    "daily": "daily",
    "source": "sources",
    "misc": "misc",
}


def _slugify(title: str) -> str:
    """Convert a title to a filename-safe slug."""
    slug = title.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = slug.strip("-")
    return slug[:80] or "untitled"


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _now_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


class WikiStore:
    """Filesystem-backed personal wiki."""

    def __init__(self, wiki_root: str | None = None):
        self.root = Path(wiki_root or settings.wiki_root).expanduser()

    def initialize(self):
        """Scaffold the directory structure and generate CLAUDE.md if missing."""
        (self.root / "raw").mkdir(parents=True, exist_ok=True)
        (self.root / "wiki").mkdir(exist_ok=True)
        (self.root / "tasks").mkdir(exist_ok=True)
        for subdir in PAGE_DIRS.values():
            (self.root / "wiki" / subdir).mkdir(exist_ok=True)

        if not (self.root / "CLAUDE.md").exists():
            from services.wiki.schema import generate_claude_md
            (self.root / "CLAUDE.md").write_text(generate_claude_md())
            logger.info(f"Generated CLAUDE.md at {self.root / 'CLAUDE.md'}")

        if not (self.root / "index.md").exists():
            (self.root / "index.md").write_text(
                "# OMNI Wiki Index\n\n"
                "_Auto-generated catalog of all wiki pages._\n\n"
                "---\n\n"
            )

        if not (self.root / "log.md").exists():
            (self.root / "log.md").write_text(
                "# OMNI Log\n\n"
                "_Chronological record of all wiki operations._\n\n"
                "---\n\n"
            )

        logger.info(f"Wiki initialized at {self.root}")

    # ──────────────────────────────────────────────
    # Raw Input
    # ──────────────────────────────────────────────

    def save_raw(self, content: str, source: str,
                 metadata: dict | None = None) -> str:
        """Save raw input to raw/. Returns the filename."""
        date = _now_iso()
        uid = uuid4().hex[:6]
        filename = f"{date}_{source}_{uid}.md"
        path = self.root / "raw" / filename

        lines = [
            f"# Raw Input — {source}",
            f"**Date:** {_now_timestamp()}",
            f"**Source:** {source}",
        ]
        if metadata:
            for k, v in metadata.items():
                lines.append(f"**{k}:** {v}")
        lines += ["", "---", "", content]

        path.write_text("\n".join(lines), encoding="utf-8")
        logger.info(f"Saved raw input: {filename}")
        return filename

    def save_raw_binary(self, data: bytes, extension: str,
                        source: str) -> str:
        """Save binary raw input (images, audio). Returns filename."""
        date = _now_iso()
        uid = uuid4().hex[:6]
        extension = re.sub(r"[^\w]", "", extension)[:10]
        filename = f"{date}_{source}_{uid}.{extension}"
        path = self.root / "raw" / filename
        path.write_bytes(data)
        logger.info(f"Saved raw binary: {filename}")
        return filename

    # ──────────────────────────────────────────────
    # Wiki Pages
    # ──────────────────────────────────────────────

    def write_page(self, title: str, page_type: str, body: str,
                   summary: str, sources: list[str] | None = None,
                   tags: list[str] | None = None,
                   related: list[dict] | None = None) -> Path:
        """Create or overwrite a wiki page. Returns the file path.

        related: list of {"title": "...", "description": "..."} dicts
        """
        subdir = PAGE_DIRS.get(page_type, "misc")
        slug = _slugify(title)
        path = self.root / "wiki" / subdir / f"{slug}.md"

        frontmatter = {
            "title": title,
            "type": page_type,
            "created": _now_iso(),
            "updated": _now_iso(),
            "summary": summary,
        }
        if sources:
            frontmatter["sources"] = sources
        if tags:
            frontmatter["tags"] = tags

        content = "---\n"
        content += yaml.dump(frontmatter, default_flow_style=False,
                             allow_unicode=True, sort_keys=False)
        content += "---\n\n"
        content += body

        if related:
            content += "\n\n## Related\n"
            for r in related:
                content += f"- [[{r['title']}]] — {r['description']}\n"

        path.write_text(content, encoding="utf-8")
        logger.info(f"Wrote wiki page: {subdir}/{slug}.md")
        return path

    def update_page(self, path: Path, body: str | None = None,
                    summary: str | None = None,
                    tags: list[str] | None = None,
                    related: list[dict] | None = None,
                    extra_sources: list[str] | None = None) -> Path:
        """Update an existing wiki page, preserving what isn't changed."""
        existing = self.read_page(path)
        if not existing:
            raise FileNotFoundError(f"Page not found: {path}")

        fm = existing["frontmatter"]
        fm["updated"] = _now_iso()

        if summary is not None:
            fm["summary"] = summary
        if tags is not None:
            fm["tags"] = tags
        if extra_sources:
            existing_sources = fm.get("sources", [])
            fm["sources"] = list(set(existing_sources + extra_sources))

        page_body = body if body is not None else existing["body"]

        # Strip existing Related section from body if replacing
        if related is not None:
            page_body = re.sub(
                r"\n## Related\n.*", "", page_body, flags=re.DOTALL
            ).rstrip()

        content = "---\n"
        content += yaml.dump(fm, default_flow_style=False,
                             allow_unicode=True, sort_keys=False)
        content += "---\n\n"
        content += page_body

        if related:
            content += "\n\n## Related\n"
            for r in related:
                content += f"- [[{r['title']}]] — {r['description']}\n"

        path.write_text(content, encoding="utf-8")
        logger.info(f"Updated wiki page: {path.relative_to(self.root)}")
        return path

    def read_page(self, path: Path) -> dict | None:
        """Read a wiki page, returning frontmatter and body separately."""
        if not path.exists():
            return None
        text = path.read_text(encoding="utf-8")
        return self._parse_page(text, path)

    def find_page(self, title: str) -> Path | None:
        """Find a wiki page by title (checks slug and frontmatter)."""
        slug = _slugify(title)

        # Fast path: check by slug across all subdirs
        for subdir in PAGE_DIRS.values():
            candidate = self.root / "wiki" / subdir / f"{slug}.md"
            if candidate.exists():
                return candidate

        # Slow path: scan frontmatter titles
        for page_path in (self.root / "wiki").rglob("*.md"):
            page = self.read_page(page_path)
            if page and page["frontmatter"].get("title", "").lower() == title.lower():
                return page_path

        return None

    def delete_page(self, path: Path) -> bool:
        """Delete a wiki page."""
        if path.exists() and path.is_relative_to(self.root / "wiki"):
            path.unlink()
            logger.info(f"Deleted wiki page: {path.relative_to(self.root)}")
            return True
        return False

    # ──────────────────────────────────────────────
    # Search
    # ──────────────────────────────────────────────

    def search(self, query: str, type_filter: str | None = None,
               limit: int = 20) -> list[dict]:
        """Keyword search across wiki pages (frontmatter + body).

        Combines two signals:
        - Literal full-query substring match (high weight — exact-name searches).
        - Per-token match after stopword removal (lower weight — handles
          natural-language questions like "what are the projects I worked on").
        """
        query_lower = query.lower()

        tokens = [
            w for w in re.findall(r"[a-z']+", query_lower)
            if w not in _SEARCH_STOPWORDS and len(w) >= 2
        ]

        results = []

        for page_path in (self.root / "wiki").rglob("*.md"):
            text = page_path.read_text(encoding="utf-8")
            page = self._parse_page(text, page_path)
            if not page:
                continue

            fm = page["frontmatter"]

            if type_filter and fm.get("type") != type_filter:
                continue

            score = 0.0
            title = fm.get("title", "").lower()
            summary = fm.get("summary", "").lower()
            tags = [t.lower() for t in fm.get("tags", [])]
            body_lower = page["body"].lower()

            # Literal full-query match (preserves exact-name lookup).
            if query_lower in title:
                score += 10.0
            if query_lower in summary:
                score += 5.0
            if any(query_lower in t for t in tags):
                score += 3.0
            if query_lower in body_lower:
                score += 1.0

            # Per-token match (handles multi-word natural-language queries).
            for tok in tokens:
                if tok in title:
                    score += 4.0
                if tok in summary:
                    score += 2.0
                if any(tok in t for t in tags):
                    score += 1.5
                if tok in body_lower:
                    score += 0.5

            if score > 0:
                results.append({
                    "path": str(page_path.relative_to(self.root)),
                    "title": fm.get("title", ""),
                    "type": fm.get("type", ""),
                    "summary": fm.get("summary", ""),
                    "tags": fm.get("tags", []),
                    "score": score,
                    "created": fm.get("created", ""),
                    "updated": fm.get("updated", ""),
                })

        results.sort(key=lambda r: r["score"], reverse=True)
        return results[:limit]

    # ──────────────────────────────────────────────
    # Index & Log
    # ──────────────────────────────────────────────

    def rebuild_index(self):
        """Regenerate index.md from all wiki page frontmatter."""
        pages_by_type: dict[str, list[dict]] = {}

        for page_path in sorted((self.root / "wiki").rglob("*.md")):
            page = self.read_page(page_path)
            if not page:
                continue
            fm = page["frontmatter"]
            ptype = fm.get("type", "misc")
            rel_path = page_path.relative_to(self.root)

            entry = {
                "title": fm.get("title", page_path.stem),
                "summary": fm.get("summary", ""),
                "path": str(rel_path),
            }
            pages_by_type.setdefault(ptype, []).append(entry)

        lines = [
            "# OMNI Wiki Index",
            "",
            f"_Auto-generated on {_now_timestamp()}. "
            f"{sum(len(v) for v in pages_by_type.values())} pages total._",
            "",
            "---",
            "",
        ]

        for ptype in sorted(pages_by_type.keys()):
            entries = pages_by_type[ptype]
            lines.append(f"## {ptype.title()} ({len(entries)})")
            lines.append("")
            for e in sorted(entries, key=lambda x: x["title"]):
                lines.append(
                    f"- [{e['title']}]({e['path']}) — {e['summary']}"
                )
            lines.append("")

        (self.root / "index.md").write_text("\n".join(lines), encoding="utf-8")
        logger.info("Rebuilt index.md")

    def append_log(self, operation: str, details: str):
        """Append an entry to log.md."""
        entry = f"## [{_now_timestamp()}] {operation} | {details}\n\n"
        log_path = self.root / "log.md"
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(entry)

    # ──────────────────────────────────────────────
    # Dashboard Support
    # ──────────────────────────────────────────────

    def get_all_pages(self) -> list[dict]:
        """Get frontmatter for all wiki pages (for dashboard/API)."""
        pages = []
        for page_path in (self.root / "wiki").rglob("*.md"):
            page = self.read_page(page_path)
            if not page:
                continue
            fm = page["frontmatter"]
            fm["path"] = str(page_path.relative_to(self.root))
            pages.append(fm)
        return pages

    def get_all_links(self) -> list[dict]:
        """Parse all [[links]] across wiki pages. Returns deduplicated edges.

        For each source->target pair, keeps the one with the longest
        description (from the ## Related section) and drops duplicates
        from body text mentions.
        """
        # key: (source, target) -> best description
        seen: dict[tuple[str, str], str] = {}

        for page_path in (self.root / "wiki").rglob("*.md"):
            text = page_path.read_text(encoding="utf-8")
            page = self._parse_page(text, page_path)
            if not page:
                continue

            source_title = page["frontmatter"].get("title", page_path.stem)

            for match in re.finditer(r"\[\[([^\]]+)\]\]", text):
                target_title = match.group(1)
                line_start = text.rfind("\n", 0, match.start()) + 1
                line = text[line_start:text.find("\n", match.end())]
                desc_match = re.search(r"—\s*(.+)$", line)
                description = desc_match.group(1).strip() if desc_match else ""

                key = (source_title, target_title)
                existing = seen.get(key, "")
                if len(description) > len(existing):
                    seen[key] = description

        return [
            {"source": src, "target": tgt, "description": desc}
            for (src, tgt), desc in seen.items()
        ]

    def stats(self) -> dict:
        """Get wiki statistics."""
        raw_count = len(list((self.root / "raw").glob("*")))
        pages = self.get_all_pages()
        type_counts: dict[str, int] = {}
        for p in pages:
            t = p.get("type", "misc")
            type_counts[t] = type_counts.get(t, 0) + 1
        link_count = len(self.get_all_links())

        return {
            "total_pages": len(pages),
            "total_raw": raw_count,
            "total_links": link_count,
            "page_types": type_counts,
            "wiki_root": str(self.root),
        }

    # ──────────────────────────────────────────────
    # Tasks
    # ──────────────────────────────────────────────

    def append_task(self, text: str, due_date: str | None = None,
                    links: list[str] | None = None,
                    target_date: str | None = None) -> dict:
        """Append a task line to a daily task file.

        target_date: which day's file to write to (defaults to today, UTC).
        Returns the created task object.
        """
        date = target_date or _now_iso()
        path = self.root / "tasks" / f"{date}.md"

        # Build line: "- [ ] text 📅 YYYY-MM-DD [[Link1]] [[Link2]]"
        parts = [f"- [ ] {text.strip()}"]
        if due_date:
            parts.append(f"📅 {due_date}")
        if links:
            for link in links:
                parts.append(f"[[{link}]]")
        line = " ".join(parts)

        # Create file with header if missing
        if not path.exists():
            path.write_text(
                f"# Tasks — {date}\n\n{line}\n",
                encoding="utf-8",
            )
        else:
            with open(path, "a", encoding="utf-8") as f:
                f.write(line + "\n")

        logger.info(f"Appended task to tasks/{date}.md: {text[:60]}")
        return {
            "file": f"tasks/{date}.md",
            "text": text.strip(),
            "due_date": due_date,
            "links": links or [],
            "completed": False,
            "created_date": date,
        }

    def get_all_tasks(self) -> list[dict]:
        """Scan tasks/*.md for all checkbox lines, return parsed list."""
        tasks_dir = self.root / "tasks"
        if not tasks_dir.exists():
            return []

        results = []
        # Pattern: optional indent, "- [", state char, "]", space, rest of line
        task_re = re.compile(r"^\s*-\s*\[([ xX])\]\s+(.+)$")
        date_re = re.compile(r"📅\s*(\d{4}-\d{2}-\d{2})")
        link_re = re.compile(r"\[\[([^\]]+)\]\]")

        for path in sorted(tasks_dir.glob("*.md")):
            created_date = path.stem  # YYYY-MM-DD from filename
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue

            for line_num, raw_line in enumerate(lines, start=1):
                m = task_re.match(raw_line)
                if not m:
                    continue
                state = m.group(1).strip()
                rest = m.group(2)

                # Extract due date and links, then strip them from text
                due_date = None
                date_match = date_re.search(rest)
                if date_match:
                    due_date = date_match.group(1)

                links = link_re.findall(rest)

                text = link_re.sub("", date_re.sub("", rest))
                text = re.sub(r"\s+", " ", text).strip()

                results.append({
                    "file": f"tasks/{path.name}",
                    "line": line_num,
                    "completed": state.lower() == "x",
                    "text": text,
                    "due_date": due_date,
                    "links": links,
                    "created_date": created_date,
                    "raw": raw_line,
                })

        return results

    def toggle_task(self, file: str, line: int) -> dict | None:
        """Toggle a task's completion state by file path and 1-based line number.

        Returns the updated task object, or None if not found.
        """
        # Restrict to tasks/ subdirectory
        if not file.startswith("tasks/") or ".." in file:
            return None
        path = self.root / file
        if not path.exists() or not path.resolve().is_relative_to(
            (self.root / "tasks").resolve()
        ):
            return None

        lines = path.read_text(encoding="utf-8").splitlines()
        if line < 1 or line > len(lines):
            return None

        idx = line - 1
        original = lines[idx]
        # Flip [ ] <-> [x]
        if re.match(r"^\s*-\s*\[ \]\s+", original):
            updated = re.sub(r"\[ \]", "[x]", original, count=1)
        elif re.match(r"^\s*-\s*\[[xX]\]\s+", original):
            updated = re.sub(r"\[[xX]\]", "[ ]", original, count=1)
        else:
            return None

        lines[idx] = updated
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        # Re-parse the updated line for response
        all_tasks = self.get_all_tasks()
        for t in all_tasks:
            if t["file"] == file and t["line"] == line:
                return t
        return None

    # ──────────────────────────────────────────────
    # Internal
    # ──────────────────────────────────────────────

    def _parse_page(self, text: str, path: Path) -> dict | None:
        """Parse a markdown page with YAML frontmatter."""
        if not text.startswith("---"):
            return {"frontmatter": {"title": path.stem}, "body": text}

        parts = text.split("---", 2)
        if len(parts) < 3:
            return {"frontmatter": {"title": path.stem}, "body": text}

        try:
            fm = yaml.safe_load(parts[1]) or {}
        except yaml.YAMLError:
            fm = {"title": path.stem}

        body = parts[2].strip()
        return {"frontmatter": fm, "body": body}
