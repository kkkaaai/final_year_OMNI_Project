"""
SQLite search index for memory files.
NOT the source of truth -- Markdown files are.

Tables:
- memory_fts: FTS5 full-text search over chunks
- chunk_metadata: Chunk content, hashes, and source tracking
- memory_vec: Vector embeddings for semantic search (via sqlite-vec)
- index_metadata: File-level hash tracking to skip unchanged files
"""

import sqlite3
import logging

import sqlite_vec

from config import settings

logger = logging.getLogger("omnift.database")

DB_PATH = settings.workspace_path / "search_index.sqlite"


def get_db() -> sqlite3.Connection:
    """Get a connection to the search index database with sqlite-vec loaded."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(DB_PATH))
    db.row_factory = sqlite3.Row
    db.enable_load_extension(True)
    sqlite_vec.load(db)
    db.enable_load_extension(False)
    return db


def init_db():
    """Create all tables for hybrid search (FTS5 + vector)."""
    db = get_db()

    # FTS5 full-text search (existing)
    db.executescript("""
        CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts
        USING fts5(
            content,
            source_file,
            section,
            updated_at
        );

        CREATE TABLE IF NOT EXISTS index_metadata (
            file_path TEXT PRIMARY KEY,
            last_indexed_at TEXT,
            file_hash TEXT
        );

        CREATE TABLE IF NOT EXISTS chunk_metadata (
            chunk_id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            source_file TEXT NOT NULL,
            section TEXT,
            chunk_index INTEGER,
            updated_at TEXT NOT NULL
        );
    """)

    # Index for fast dedup lookups
    db.execute("""
        CREATE INDEX IF NOT EXISTS idx_chunk_hash
        ON chunk_metadata(content_hash)
    """)

    # Vector table (sqlite-vec)
    dims = settings.embedding_dimensions
    db.execute(f"""
        CREATE VIRTUAL TABLE IF NOT EXISTS memory_vec
        USING vec0(
            chunk_id INTEGER PRIMARY KEY,
            embedding float[{dims}] distance_metric=cosine
        )
    """)

    db.commit()
    db.close()
    logger.info("Database initialized (FTS5 + vec0, dims=%d)", dims)
