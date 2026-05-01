"""
Hybrid search index over Markdown memory files.
Combines SQLite FTS5 (keyword) + sqlite-vec (semantic) for best-of-both-worlds retrieval.

Markdown files remain the source of truth. This module:
1. Chunks files with a sliding window (~400 tokens, 80-token overlap)
2. Embeds chunks via OpenAI text-embedding-3-small
3. Stores embeddings in sqlite-vec, text in FTS5
4. Searches with Reciprocal Rank Fusion (70% vector + 30% keyword)

Graceful degradation: if embeddings are unavailable, falls back to FTS5-only.
"""

import hashlib
import logging
import struct
from pathlib import Path
from datetime import datetime

from config import settings
from models.database import get_db, init_db
from services.memory.embeddings import EmbeddingService

logger = logging.getLogger("omnift.search")

# Chunking parameters
CHUNK_TARGET_CHARS = 1600   # ~400 tokens
CHUNK_OVERLAP_CHARS = 320   # ~80 tokens
MIN_CHUNK_CHARS = 40

# RRF parameters
RRF_K = 60  # Standard Reciprocal Rank Fusion constant
VECTOR_WEIGHT = 0.7
KEYWORD_WEIGHT = 0.3


def _serialize_f32(vec: list[float]) -> bytes:
    """Serialize a float list to bytes for sqlite-vec."""
    return struct.pack(f"{len(vec)}f", *vec)


class MemorySearch:
    """Hybrid search across all Markdown memory files (FTS5 + vector)."""

    def __init__(self):
        init_db()
        self.embedder = EmbeddingService()

    # -- Chunking -------------------------------------------------------------

    def _chunk_sliding(self, content: str, filename: str) -> list[dict]:
        """
        Split Markdown into ~400-token chunks with overlap.
        Line-aware: never splits mid-line. Tracks section headers.
        """
        lines = content.split("\n")
        chunks: list[dict] = []
        current_section = filename
        current_lines: list[str] = []
        current_chars = 0
        chunk_index = 0

        for line in lines:
            # Track section headers
            if line.startswith("# "):
                current_section = line.lstrip("#").strip()

            current_lines.append(line)
            current_chars += len(line) + 1  # +1 for newline

            # Chunk is full
            if current_chars >= CHUNK_TARGET_CHARS:
                text = "\n".join(current_lines).strip()
                if len(text) >= MIN_CHUNK_CHARS:
                    chunks.append({
                        "text": text,
                        "section": current_section,
                        "index": chunk_index,
                    })
                    chunk_index += 1

                # Keep overlap: walk backwards to find ~CHUNK_OVERLAP_CHARS
                overlap_chars = 0
                overlap_start = len(current_lines)
                for i in range(len(current_lines) - 1, -1, -1):
                    overlap_chars += len(current_lines[i]) + 1
                    if overlap_chars >= CHUNK_OVERLAP_CHARS:
                        overlap_start = i
                        break

                current_lines = current_lines[overlap_start:]
                current_chars = sum(len(line) + 1 for line in current_lines)

        # Final chunk
        if current_lines:
            text = "\n".join(current_lines).strip()
            if len(text) >= MIN_CHUNK_CHARS:
                chunks.append({
                    "text": text,
                    "section": current_section,
                    "index": chunk_index,
                })

        return chunks

    # -- Indexing --------------------------------------------------------------

    def index_file(self, filepath: Path):
        """Index or re-index a single Markdown file (skip if unchanged)."""
        if not filepath.exists():
            return

        content = filepath.read_text()
        file_hash = hashlib.sha256(content.encode()).hexdigest()
        file_str = str(filepath)

        db = get_db()
        try:
            # Check if already indexed with same content hash
            existing = db.execute(
                "SELECT file_hash FROM index_metadata WHERE file_path = ?",
                (file_str,),
            ).fetchone()

            if existing and existing["file_hash"] == file_hash:
                return

            # Chunk the file
            chunks = self._chunk_sliding(content, filepath.name)
            now = datetime.now().isoformat()

            # Delete old entries for this file
            db.execute("DELETE FROM memory_fts WHERE source_file = ?", (file_str,))
            old_chunk_ids = [
                row["chunk_id"] for row in
                db.execute("SELECT chunk_id FROM chunk_metadata WHERE source_file = ?", (file_str,)).fetchall()
            ]
            old_chunk_ids = [cid for cid in old_chunk_ids if isinstance(cid, int)]
            if old_chunk_ids:
                placeholders = ",".join("?" * len(old_chunk_ids))
                db.execute(f"DELETE FROM memory_vec WHERE chunk_id IN ({placeholders})", old_chunk_ids)
            db.execute("DELETE FROM chunk_metadata WHERE source_file = ?", (file_str,))

            # Embed new chunks (batch)
            texts_to_embed = [c["text"] for c in chunks]
            embeddings = self.embedder.embed_batch(texts_to_embed)
            has_embeddings = embeddings is not None and len(embeddings) == len(chunks)

            # Insert chunks
            for i, chunk in enumerate(chunks):
                content_hash = hashlib.sha256(chunk["text"].encode()).hexdigest()

                # Insert into chunk_metadata
                cursor = db.execute(
                    "INSERT INTO chunk_metadata (content, content_hash, source_file, section, chunk_index, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (chunk["text"], content_hash, file_str, chunk["section"], chunk["index"], now),
                )
                chunk_id = cursor.lastrowid

                # Insert into FTS5 with matching rowid
                db.execute(
                    "INSERT INTO memory_fts (rowid, content, source_file, section, updated_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (chunk_id, chunk["text"], file_str, chunk["section"], now),
                )

                # Insert embedding if available
                if has_embeddings:
                    db.execute(
                        "INSERT INTO memory_vec (chunk_id, embedding) VALUES (?, ?)",
                        (chunk_id, _serialize_f32(embeddings[i])),
                    )

            # Update file metadata
            db.execute(
                "INSERT OR REPLACE INTO index_metadata (file_path, last_indexed_at, file_hash) "
                "VALUES (?, ?, ?)",
                (file_str, now, file_hash),
            )

            db.commit()

            embed_status = f", {len(chunks)} embeddings" if has_embeddings else " (no embeddings)"
            logger.info("Indexed %s: %d chunks%s", filepath.name, len(chunks), embed_status)
        finally:
            db.close()

    def index_all(self):
        """Re-index all Markdown files in workspace (skips unchanged files)."""
        workspace = settings.workspace_path

        for md_file in ["MEMORY.md", "COMMANDS.md"]:
            path = workspace / md_file
            if path.exists():
                self.index_file(path)

        sessions_dir = workspace / "sessions"
        if sessions_dir.exists():
            for session_file in sessions_dir.glob("*.md"):
                self.index_file(session_file)

        # Index arbitrary memory files in memory/ subdirectory
        memory_dir = workspace / "memory"
        if memory_dir.exists():
            for md_file in memory_dir.glob("*.md"):
                self.index_file(md_file)

    # -- Search ---------------------------------------------------------------

    def hybrid_search(self, query: str, limit: int = 5) -> list[dict]:
        """
        Hybrid search: vector similarity (70%) + FTS5 keyword (30%).
        Uses Reciprocal Rank Fusion to combine results.
        Falls back to FTS5-only if embeddings are unavailable.
        """
        # Try to embed the query
        query_embedding = self.embedder.embed_text(query)

        if query_embedding is None:
            # Graceful degradation: FTS5 only
            return self.search(query, limit=limit)

        db = get_db()
        try:
            overfetch = limit * 3  # Fetch more candidates for better fusion

            # Vector KNN search
            vec_results = {}
            try:
                rows = db.execute(
                    "SELECT chunk_id, distance FROM memory_vec "
                    "WHERE embedding MATCH ? AND k = ?",
                    (_serialize_f32(query_embedding), overfetch),
                ).fetchall()
                for rank, row in enumerate(rows):
                    vec_results[row["chunk_id"]] = rank
            except Exception as e:
                logger.warning("Vector search failed: %s", e)

            # FTS5 keyword search
            fts_results = {}
            try:
                prepared = self._prepare_query(query)
                rows = db.execute(
                    "SELECT rowid, rank FROM memory_fts "
                    "WHERE memory_fts MATCH ? "
                    "ORDER BY rank LIMIT ?",
                    (prepared, overfetch),
                ).fetchall()
                for rank, row in enumerate(rows):
                    fts_results[row["rowid"]] = rank
            except Exception as e:
                logger.warning("FTS5 search failed: %s", e)

            # Reciprocal Rank Fusion
            all_ids = set(vec_results.keys()) | set(fts_results.keys())
            scored: list[tuple[int, float]] = []

            for chunk_id in all_ids:
                score = 0.0
                if chunk_id in vec_results:
                    score += VECTOR_WEIGHT * (1.0 / (vec_results[chunk_id] + RRF_K))
                if chunk_id in fts_results:
                    score += KEYWORD_WEIGHT * (1.0 / (fts_results[chunk_id] + RRF_K))
                scored.append((chunk_id, score))

            scored.sort(key=lambda x: x[1], reverse=True)
            top_ids = [s[0] for s in scored[:limit]]

            if not top_ids:
                return []

            # Fetch full chunk data
            placeholders = ",".join("?" * len(top_ids))
            rows = db.execute(
                f"SELECT chunk_id, content, source_file, section FROM chunk_metadata "
                f"WHERE chunk_id IN ({placeholders})",
                top_ids,
            ).fetchall()

            # Build results in score order
            chunk_map = {row["chunk_id"]: row for row in rows}
            results = []
            for chunk_id, score in scored[:limit]:
                if chunk_id in chunk_map:
                    row = chunk_map[chunk_id]
                    results.append({
                        "text": row["content"],
                        "source": row["source_file"],
                        "section": row["section"],
                        "score": score,
                    })

            return results
        finally:
            db.close()

    def search(self, query: str, limit: int = 5) -> list[dict]:
        """FTS5 keyword search (fallback). Returns chunks by relevance."""
        db = get_db()

        try:
            results = db.execute(
                "SELECT content, source_file, section, rank "
                "FROM memory_fts "
                "WHERE memory_fts MATCH ? "
                "ORDER BY rank "
                "LIMIT ?",
                (self._prepare_query(query), limit),
            ).fetchall()

            return [
                {
                    "text": row["content"],
                    "source": row["source_file"],
                    "section": row["section"],
                    "score": -row["rank"],
                }
                for row in results
            ]
        except Exception as e:
            logger.warning("FTS5 keyword search failed: %s", e)
            return []
        finally:
            db.close()

    # -- Helpers --------------------------------------------------------------

    def _prepare_query(self, query: str) -> str:
        """Prepare a search query for FTS5. Strips special chars, uses OR matching."""
        cleaned = query.replace('"', "").replace("'", "").strip()
        words = cleaned.split()
        if not words:
            return '""'
        return " OR ".join(f'"{w}"' for w in words if w)
