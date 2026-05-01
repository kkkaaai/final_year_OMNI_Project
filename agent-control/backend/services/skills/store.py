"""Skill store — SQLite CRUD + semantic/keyword search."""

import json
import logging
import shutil
import sqlite3
import struct
from datetime import date
from pathlib import Path
from typing import Callable, Optional

from services.skills.models import Skill
from services.skills.parser import parse_skill_file

logger = logging.getLogger("omnift.skills")


def _serialize_f32(vec: list[float]) -> bytes:
    return struct.pack(f"{len(vec)}f", *vec)


class SkillStore:
    """SQLite-backed store for skill metadata, embeddings, and search."""

    def __init__(
        self,
        db_path: Path,
        embed_fn: Optional[Callable[[str], list[float]]] = None,
    ):
        self.db_path = Path(db_path)
        self.embed_fn = embed_fn
        self._init_db()

    def _get_db(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(str(self.db_path))
        db.row_factory = sqlite3.Row

        # Load sqlite-vec only if embeddings are enabled
        if self.embed_fn is not None:
            try:
                import sqlite_vec
                db.enable_load_extension(True)
                sqlite_vec.load(db)
                db.enable_load_extension(False)
            except ImportError:
                logger.warning("sqlite-vec not available, semantic search disabled")
                self.embed_fn = None

        return db

    def _init_db(self):
        db = self._get_db()
        db.execute("""
            CREATE TABLE IF NOT EXISTS skills (
                name TEXT PRIMARY KEY,
                description TEXT NOT NULL,
                body TEXT NOT NULL DEFAULT '',
                version TEXT NOT NULL DEFAULT '0.1.0',
                trigger_patterns TEXT NOT NULL DEFAULT '[]',
                apps TEXT NOT NULL DEFAULT '[]',
                author TEXT NOT NULL DEFAULT 'user',
                confidence REAL NOT NULL DEFAULT 1.0,
                executions INTEGER NOT NULL DEFAULT 0,
                last_used TEXT,
                tags TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'active',
                source_path TEXT
            )
        """)
        db.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS skills_fts USING fts5(
                name,
                description,
                trigger_patterns,
                tags
            )
        """)

        # Vector table for semantic search (only if embeddings available)
        if self.embed_fn is not None:
            try:
                # Probe embedding dimension
                probe = self.embed_fn("test")
                dims = len(probe)
                db.execute(f"""
                    CREATE VIRTUAL TABLE IF NOT EXISTS skills_vec
                    USING vec0(
                        name TEXT PRIMARY KEY,
                        embedding float[{dims}] distance_metric=cosine
                    )
                """)
            except Exception:
                logger.warning("Failed to create vector table")
                self.embed_fn = None

        db.commit()
        db.close()

    def _skill_from_row(self, row: sqlite3.Row) -> Skill:
        return Skill(
            name=row["name"],
            description=row["description"],
            body=row["body"],
            version=row["version"],
            trigger_patterns=json.loads(row["trigger_patterns"]),
            apps=json.loads(row["apps"]),
            author=row["author"],
            confidence=row["confidence"],
            executions=row["executions"],
            last_used=row["last_used"],
            tags=json.loads(row["tags"]),
            status=row["status"],
            source_path=row["source_path"],
        )

    def upsert(self, skill: Skill):
        """Insert or update a skill in the store."""
        db = self._get_db()

        # Check if skill exists for FTS update
        existing = db.execute("SELECT name FROM skills WHERE name = ?", (skill.name,)).fetchone()

        db.execute("""
            INSERT INTO skills (name, description, body, version, trigger_patterns, apps,
                               author, confidence, executions, last_used, tags, status, source_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                description=excluded.description, body=excluded.body, version=excluded.version,
                trigger_patterns=excluded.trigger_patterns, apps=excluded.apps,
                author=excluded.author, confidence=excluded.confidence,
                executions=excluded.executions, last_used=excluded.last_used,
                tags=excluded.tags, status=excluded.status, source_path=excluded.source_path
        """, (
            skill.name, skill.description, skill.body, skill.version,
            json.dumps(skill.trigger_patterns), json.dumps(skill.apps),
            skill.author, skill.confidence, skill.executions, skill.last_used,
            json.dumps(skill.tags), skill.status, skill.source_path,
        ))

        # Update FTS index
        if existing:
            db.execute("DELETE FROM skills_fts WHERE name = ?", (skill.name,))
        db.execute(
            "INSERT INTO skills_fts (name, description, trigger_patterns, tags) VALUES (?, ?, ?, ?)",
            (skill.name, skill.description,
             " ".join(skill.trigger_patterns), " ".join(skill.tags)),
        )

        # Update vector embedding
        if self.embed_fn is not None:
            try:
                embedding = self.embed_fn(skill.description)
                if embedding:
                    db.execute("DELETE FROM skills_vec WHERE name = ?", (skill.name,))
                    db.execute(
                        "INSERT INTO skills_vec (name, embedding) VALUES (?, ?)",
                        (skill.name, _serialize_f32(embedding)),
                    )
            except Exception as e:
                logger.warning("Failed to embed skill '%s': %s", skill.name, e)

        db.commit()
        db.close()

    def get(self, name: str) -> Optional[Skill]:
        db = self._get_db()
        row = db.execute("SELECT * FROM skills WHERE name = ?", (name,)).fetchone()
        db.close()
        return self._skill_from_row(row) if row else None

    def list_all(self, status: Optional[str] = None) -> list[Skill]:
        db = self._get_db()
        if status:
            rows = db.execute("SELECT * FROM skills WHERE status = ?", (status,)).fetchall()
        else:
            rows = db.execute("SELECT * FROM skills").fetchall()
        db.close()
        return [self._skill_from_row(r) for r in rows]

    def update_confidence(self, name: str, delta: float) -> None:
        """Adjust confidence by delta, floored at 0.0."""
        db = self._get_db()
        db.execute("""
            UPDATE skills
            SET confidence = MAX(0.0, confidence + ?)
            WHERE name = ?
        """, (delta, name))
        db.commit()
        db.close()

    def record_execution(self, name: str, success: bool):
        """Increment execution count and update last_used on success."""
        if not success:
            return
        db = self._get_db()
        db.execute("""
            UPDATE skills
            SET executions = executions + 1, last_used = ?
            WHERE name = ?
        """, (date.today().isoformat(), name))
        db.commit()
        db.close()

    def search(self, query: str, top_k: int = 3) -> list[Skill]:
        """Search skills by semantic similarity (if available) or keyword fallback."""
        # Try semantic search first
        if self.embed_fn is not None:
            results = self._semantic_search(query, top_k)
            if results:
                return results

        # Fallback to keyword search
        return self._keyword_search(query, top_k)

    def _semantic_search(self, query: str, top_k: int) -> list[Skill]:
        try:
            embedding = self.embed_fn(query)
            if not embedding:
                return []
        except Exception:
            return []

        db = self._get_db()
        rows = db.execute("""
            SELECT s.* FROM skills_vec v
            JOIN skills s ON s.name = v.name
            WHERE s.status IN ('active', 'confirmed')
            ORDER BY vec_distance_cosine(v.embedding, ?)
            LIMIT ?
        """, (_serialize_f32(embedding), top_k)).fetchall()
        db.close()
        return [self._skill_from_row(r) for r in rows]

    def _keyword_search(self, query: str, top_k: int) -> list[Skill]:
        db = self._get_db()
        # FTS5 match on description and trigger patterns
        rows = db.execute("""
            SELECT s.* FROM skills_fts f
            JOIN skills s ON s.name = f.name
            WHERE skills_fts MATCH ?
            AND s.status IN ('active', 'confirmed')
            LIMIT ?
        """, (query, top_k)).fetchall()
        db.close()
        return [self._skill_from_row(r) for r in rows]

    def archive(self, name: str, skills_dir: Path, archive_dir: Path):
        """Move a skill to .archive/ and mark as deprecated. Never deletes."""
        db = self._get_db()
        db.execute("UPDATE skills SET status = 'deprecated' WHERE name = ?", (name,))
        db.commit()
        db.close()

        # Move skill directory to archive
        source = skills_dir / name
        dest = archive_dir / name
        if source.exists():
            archive_dir.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(dest))
            logger.info("Archived skill '%s' to %s", name, dest)


def discover_skill_files(directories: list[Path]) -> list[Skill]:
    """Discover SKILL.md files from directories, later directories take precedence.

    Args:
        directories: Ordered list [bundled, user, workspace]. Last wins on name conflicts.
    """
    skills_by_name: dict[str, Skill] = {}

    for dir_path in directories:
        if not dir_path.exists():
            continue
        for skill_md in dir_path.glob("*/SKILL.md"):
            try:
                skill = parse_skill_file(skill_md)
                skills_by_name[skill.name] = skill  # Later dirs overwrite earlier
            except Exception as e:
                logger.warning("Failed to parse %s: %s", skill_md, e)

    return list(skills_by_name.values())
