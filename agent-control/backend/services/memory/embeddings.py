"""
OpenAI embedding service for semantic memory search.
Uses text-embedding-3-small with Matryoshka dimensionality reduction (512 dims).

Graceful degradation: if OPENAI_API_KEY is missing or API is unreachable,
all methods return None and the system falls back to FTS5 keyword search.
"""

import logging
from typing import Optional

from config import settings

logger = logging.getLogger("omnift.embeddings")

# Lazy-loaded OpenAI client (only created if API key is available)
_client = None
_available: Optional[bool] = None


def _get_client():
    """Lazy-init the OpenAI client. Returns None if no API key."""
    global _client, _available
    if _available is False:
        return None
    if _client is not None:
        return _client

    if not settings.openai_api_key:
        logger.warning("OPENAI_API_KEY not set — semantic search disabled, using FTS5 only")
        _available = False
        return None

    try:
        from openai import OpenAI
        _client = OpenAI(api_key=settings.openai_api_key)
        _available = True
        logger.info("OpenAI embedding service initialized (model=%s, dims=%d)",
                     settings.embedding_model, settings.embedding_dimensions)
        return _client
    except Exception as e:
        logger.error("Failed to initialize OpenAI client: %s", e)
        _available = False
        return None


class EmbeddingService:
    """Generate text embeddings via OpenAI API."""

    def embed_text(self, text: str) -> Optional[list[float]]:
        """Embed a single text string. Returns None on failure."""
        client = _get_client()
        if not client:
            return None

        try:
            response = client.embeddings.create(
                model=settings.embedding_model,
                input=text,
                dimensions=settings.embedding_dimensions,
            )
            return response.data[0].embedding
        except Exception as e:
            logger.error("Embedding failed: %s", e)
            return None

    def embed_batch(self, texts: list[str], max_batch: int = 100) -> Optional[list[list[float]]]:
        """Embed multiple texts in one API call. Returns None on failure."""
        if not texts:
            return []

        if len(texts) > max_batch:
            logger.warning("Batch too large (%d texts), truncating to %d", len(texts), max_batch)
            texts = texts[:max_batch]

        client = _get_client()
        if not client:
            return None

        try:
            response = client.embeddings.create(
                model=settings.embedding_model,
                input=texts,
                dimensions=settings.embedding_dimensions,
            )
            # Sort by index to ensure correct ordering
            sorted_data = sorted(response.data, key=lambda x: x.index)
            return [item.embedding for item in sorted_data]
        except Exception as e:
            logger.error("Batch embedding failed (%d texts): %s", len(texts), e)
            return None
