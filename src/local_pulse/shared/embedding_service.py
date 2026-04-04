"""Multilingual embedding service for semantic search.

Uses paraphrase-multilingual-MiniLM-L12-v2 (384 dims, 50+ languages)
via sentence-transformers.  The model is loaded lazily on first use
and kept in memory for the process lifetime.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"
EMBEDDING_DIM = 384

_model: SentenceTransformer | None = None
_model_lock = threading.Lock()


def _get_model() -> SentenceTransformer:
    global _model  # noqa: PLW0603
    if _model is None:
        with _model_lock:
            if _model is None:
                from sentence_transformers import SentenceTransformer

                logger.info("Loading embedding model %s …", MODEL_NAME)
                _model = SentenceTransformer(MODEL_NAME)
                logger.info("Embedding model loaded")
    return _model


def preload_model() -> None:
    """Eagerly load the model (call from FastAPI lifespan / worker startup)."""
    _get_model()


_SCALAR_KEYS = ("title", "venue_name", "venue_city", "event_type", "date")
_LIST_KEYS = ("artists", "genre_tags", "tags")
_FULL_TEXT_LIMIT = 500


def build_event_embedding_text(blob: dict[str, Any]) -> str:
    """Build a single string for embedding from search_blob fields."""
    parts: list[str] = []
    for key in _SCALAR_KEYS:
        val = blob.get(key)
        if val and isinstance(val, str) and val.strip():
            parts.append(val.strip())
    for key in _LIST_KEYS:
        val = blob.get(key)
        if isinstance(val, list):
            parts.extend(s.strip() for s in val if isinstance(s, str) and s.strip())
    ft = blob.get("full_text", "")
    if ft:
        parts.append(ft[:_FULL_TEXT_LIMIT])
    return " | ".join(parts)


def format_pgvector_literal(embedding: list[float]) -> str:
    """Format a float list as a pgvector-compatible string literal."""
    return "[" + ",".join(str(v) for v in embedding) + "]"


def encode_text(text: str) -> list[float]:
    """Encode a single text string to a 384-dim vector."""
    model = _get_model()
    return model.encode([text])[0].tolist()


async def aencode_text(text: str) -> list[float]:
    """Encode a single text string, offloaded to a thread to avoid blocking the event loop."""
    return await asyncio.to_thread(encode_text, text)


def encode_texts(texts: list[str]) -> list[list[float]]:
    """Batch-encode multiple texts."""
    model = _get_model()
    embeddings = model.encode(texts, batch_size=32, show_progress_bar=False)
    return [e.tolist() for e in embeddings]


async def compute_and_store_embedding(
    conn: Any,
    poster_id: str,
    search_blob: dict[str, Any],
) -> None:
    """Compute embedding for a poster's search_blob and store it.

    Uses string-format vector cast to avoid requiring pgvector
    driver registration on the asyncpg connection.
    """
    text = build_event_embedding_text(search_blob)
    if not text.strip():
        return
    embedding = await aencode_text(text)
    vec_literal = format_pgvector_literal(embedding)
    await conn.execute(
        "UPDATE posters SET search_embedding = $1::vector WHERE poster_id = $2",
        vec_literal,
        poster_id,
    )


async def safe_compute_and_store_embedding(
    conn: Any,
    poster_id: str,
    search_blob: dict[str, Any],
) -> None:
    """Wrapper that swallows failures so embedding never blocks ingestion/edits."""
    try:
        await compute_and_store_embedding(conn, poster_id, search_blob)
    except Exception:
        logger.warning("Embedding computation failed for %s", poster_id, exc_info=True)
