"""Multilingual embedding service for semantic search.

Uses paraphrase-multilingual-MiniLM-L12-v2 (384 dims, 50+ languages).

Two backends are supported, chosen automatically based on available packages:
- **ONNX** (preferred for frontend): ``onnxruntime`` + ``tokenizers`` only,
  ~150 MB RSS, ~1-2 s cold start, ~20 ms per query.
- **PyTorch** (fallback / queue-worker): full ``sentence-transformers``,
  ~500 MB RSS, ~6 s cold start, ~10 ms per query.

The ONNX model is downloaded at Docker build time via ``optimum-cli`` and
stored under ``/app/models/minilm-onnx``.  If that directory is absent the
service falls back to PyTorch via ``sentence-transformers``.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"
ONNX_MODEL_DIR = os.environ.get("EMBEDDING_MODEL_DIR", "/app/models/minilm-onnx")

_encoder: _Encoder | None = None
_encoder_lock = threading.Lock()


class EmbeddingBackendUnavailableError(RuntimeError):
    """Raised when no embedding backend is installed or configured."""


class _Encoder:
    """Thin interface so callers don't care about the backend."""

    def encode(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError

    def encode_one(self, text: str) -> list[float]:
        return self.encode([text])[0]


class _OnnxEncoder(_Encoder):
    def __init__(self, model_dir: str) -> None:
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ModuleNotFoundError as exc:
            missing_module = exc.name or "onnxruntime"
            raise EmbeddingBackendUnavailableError(
                f"ONNX embedding backend is unavailable because Python package "
                f"'{missing_module}' is not installed."
            ) from exc

        self._tokenizer = Tokenizer.from_file(os.path.join(model_dir, "tokenizer.json"))
        self._tokenizer.enable_padding()
        self._tokenizer.enable_truncation(max_length=128)
        self._session = ort.InferenceSession(
            os.path.join(model_dir, "model.onnx"),
            providers=["CPUExecutionProvider"],
        )

    def encode(self, texts: list[str]) -> list[list[float]]:
        encoded = self._tokenizer.encode_batch(texts)
        input_ids = np.array([e.ids for e in encoded], dtype=np.int64)
        attention_mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
        token_type_ids = np.zeros_like(input_ids)

        outputs = self._session.run(
            None,
            {
                "input_ids": input_ids,
                "attention_mask": attention_mask,
                "token_type_ids": token_type_ids,
            },
        )
        token_embeddings = outputs[0]
        mask = np.expand_dims(attention_mask, -1).astype(np.float32)
        pooled = np.sum(token_embeddings * mask, axis=1) / np.clip(mask.sum(axis=1), 1e-9, None)
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        return (pooled / norms).tolist()


class _SentenceTransformerEncoder(_Encoder):
    def __init__(self) -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ModuleNotFoundError as exc:
            missing_module = exc.name or "sentence_transformers"
            raise EmbeddingBackendUnavailableError(
                "sentence-transformers fallback is unavailable because Python "
                f"package '{missing_module}' is not installed."
            ) from exc

        self._model = SentenceTransformer(MODEL_NAME)

    def encode(self, texts: list[str]) -> list[list[float]]:
        embeddings = self._model.encode(texts, batch_size=32, show_progress_bar=False)
        return [e.tolist() for e in embeddings]


def _build_encoder() -> _Encoder:
    onnx_path = os.path.join(ONNX_MODEL_DIR, "model.onnx")
    if os.path.isfile(onnx_path):
        logger.info("Loading ONNX embedding model from %s", ONNX_MODEL_DIR)
        enc = _OnnxEncoder(ONNX_MODEL_DIR)
        logger.info("ONNX embedding model loaded")
        return enc
    logger.info("ONNX model not found at %s, falling back to sentence-transformers", ONNX_MODEL_DIR)
    try:
        enc = _SentenceTransformerEncoder()
    except EmbeddingBackendUnavailableError as exc:
        raise EmbeddingBackendUnavailableError(
            f"No embedding backend is available: ONNX model not found at {ONNX_MODEL_DIR} and {exc}"
        ) from exc
    logger.info("sentence-transformers embedding model loaded")
    return enc


def _get_encoder() -> _Encoder:
    global _encoder  # noqa: PLW0603
    if _encoder is None:
        with _encoder_lock:
            if _encoder is None:
                _encoder = _build_encoder()
    return _encoder


def preload_model() -> None:
    """Eagerly load the model (call from FastAPI lifespan / worker startup)."""
    _get_encoder()


_CONTEXT_SCALAR_KEYS = ("title", "venue_name", "venue_city", "event_type", "date")
_CONTEXT_LIST_KEYS = ("artists", "genre_tags", "tags")
_FULL_TEXT_LIMIT = 500

_IDENTITY_SCALAR_KEYS = ("event_type", "title")
_IDENTITY_LIST_KEYS = ("genre_tags", "tags")


def _build_text(
    blob: dict[str, Any],
    scalar_keys: tuple[str, ...],
    list_keys: tuple[str, ...],
    full_text_limit: int = 0,
) -> str:
    parts: list[str] = []
    for key in scalar_keys:
        val = blob.get(key)
        if val and isinstance(val, str) and val.strip():
            parts.append(val.strip())
    for key in list_keys:
        val = blob.get(key)
        if isinstance(val, list):
            parts.extend(s.strip() for s in val if isinstance(s, str) and s.strip())
    if full_text_limit:
        ft = blob.get("full_text", "")
        if ft:
            parts.append(ft[:full_text_limit])
    return " | ".join(parts)


def build_event_embedding_text(blob: dict[str, Any]) -> str:
    """Build full context string for the main embedding."""
    return _build_text(blob, _CONTEXT_SCALAR_KEYS, _CONTEXT_LIST_KEYS, _FULL_TEXT_LIMIT)


def build_event_identity_text(blob: dict[str, Any]) -> str:
    """Build compact identity string (~10 tokens) for short-query matching."""
    return _build_text(blob, _IDENTITY_SCALAR_KEYS, _IDENTITY_LIST_KEYS)


def format_pgvector_literal(embedding: list[float]) -> str:
    """Format a float list as a pgvector-compatible string literal."""
    return "[" + ",".join(str(v) for v in embedding) + "]"


def encode_text(text: str) -> list[float]:
    """Encode a single text string to a 384-dim vector."""
    return _get_encoder().encode_one(text)


async def aencode_text(text: str) -> list[float]:
    """Encode a single text string, offloaded to a thread to avoid blocking the event loop."""
    return await asyncio.to_thread(encode_text, text)


def encode_texts(texts: list[str]) -> list[list[float]]:
    """Batch-encode multiple texts."""
    return _get_encoder().encode(texts)


async def compute_and_store_embedding(
    conn: Any,
    poster_id: str,
    search_blob: dict[str, Any],
) -> None:
    """Compute dual embeddings (context + identity) and store both.

    Uses string-format vector cast to avoid requiring pgvector
    driver registration on the asyncpg connection.
    """
    context_text = build_event_embedding_text(search_blob).strip()
    identity_text = build_event_identity_text(search_blob).strip()

    if not context_text and not identity_text:
        return

    texts = [t for t in (context_text, identity_text) if t]
    embeddings = await asyncio.to_thread(encode_texts, texts)

    idx = 0
    context_literal = None
    identity_literal = None
    if context_text:
        context_literal = format_pgvector_literal(embeddings[idx])
        idx += 1
    if identity_text:
        identity_literal = format_pgvector_literal(embeddings[idx])

    await conn.execute(
        """UPDATE posters
           SET search_embedding = $1::vector,
               search_embedding_identity = $2::vector
           WHERE poster_id = $3""",
        context_literal,
        identity_literal,
        poster_id,
    )


async def _clear_stale_embeddings(conn: Any, poster_id: str) -> None:
    await conn.execute(
        "UPDATE posters SET search_embedding = NULL, search_embedding_identity = NULL "
        "WHERE poster_id = $1",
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
    except EmbeddingBackendUnavailableError as exc:
        logger.debug("Embedding backend unavailable for %s: %s", poster_id, exc)
        try:
            await _clear_stale_embeddings(conn, poster_id)
        except Exception:
            logger.warning("Failed to clear stale embeddings for %s", poster_id, exc_info=True)
    except Exception:
        logger.warning("Embedding computation failed for %s", poster_id, exc_info=True)
        # Null out stale embeddings so the row doesn't participate in semantic
        # search with outdated vectors after a search_blob change.
        try:
            await _clear_stale_embeddings(conn, poster_id)
        except Exception:
            logger.warning("Failed to clear stale embeddings for %s", poster_id, exc_info=True)
