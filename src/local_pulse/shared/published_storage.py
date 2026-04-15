"""Helpers for published poster storage URLs."""

import logging
import os
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import unquote, urlparse

from local_pulse.shared.path_utils import normalize_storage_key

LOCAL_POSTER_ROUTE_PREFIX = "/api/posters"
_HTTP_SCHEMES = {"http", "https"}


def normalize_public_storage_base_url(public_base_url: str) -> str:
    """Return a normalized public base URL without a trailing slash."""
    parsed = urlparse(public_base_url.strip())
    if parsed.scheme.lower() not in _HTTP_SCHEMES or not parsed.netloc:
        raise ValueError("public base URL must be an absolute http(s) URL")

    normalized_path = parsed.path.rstrip("/")
    return parsed._replace(
        scheme=parsed.scheme.lower(),
        netloc=parsed.netloc.lower(),
        path=normalized_path,
        params="",
        query="",
        fragment="",
    ).geturl()


def iter_allowed_public_storage_base_urls(*candidates: str | None) -> tuple[str, ...]:
    """Normalize and deduplicate configured public storage bases."""
    seen: set[str] = set()
    normalized: list[str] = []

    for candidate in candidates:
        if not candidate:
            continue
        value = normalize_public_storage_base_url(candidate)
        if value in seen:
            continue
        seen.add(value)
        normalized.append(value)

    return tuple(normalized)


def is_public_storage_url_allowed(public_url: str, allowed_base_urls: Sequence[str]) -> bool:
    """Return True when *public_url* matches an allowlisted public base URL."""
    if not public_url:
        return False

    parsed_url = urlparse(public_url)
    if parsed_url.scheme.lower() not in _HTTP_SCHEMES or not parsed_url.netloc:
        return False

    candidate_path = parsed_url.path.rstrip("/")
    normalized_url = parsed_url._replace(
        scheme=parsed_url.scheme.lower(),
        netloc=parsed_url.netloc.lower(),
        params="",
        query="",
        fragment="",
    )

    for base_url in allowed_base_urls:
        parsed_base = urlparse(normalize_public_storage_base_url(base_url))
        if (
            normalized_url.scheme != parsed_base.scheme
            or normalized_url.netloc != parsed_base.netloc
        ):
            continue

        base_path = parsed_base.path.rstrip("/")
        if (
            not base_path
            or candidate_path == base_path
            or candidate_path.startswith(f"{base_path}/")
        ):
            return True

    return False


def extract_storage_key_from_public_url(public_url: str, public_base_url: str) -> str:
    """Strip *public_base_url* from *public_url* and return the normalized object key."""
    normalized_base = normalize_public_storage_base_url(public_base_url)
    if not is_public_storage_url_allowed(public_url, (normalized_base,)):
        raise ValueError("public URL does not match configured base URL")

    parsed_url = urlparse(public_url)
    parsed_base = urlparse(normalized_base)
    raw_key = parsed_url.path[len(parsed_base.path.rstrip("/")) :].lstrip("/")
    return normalize_storage_key(unquote(raw_key))


def build_public_storage_url(public_base_url: str, object_key: str) -> str:
    """Build a public URL from *public_base_url* and *object_key*."""
    return (
        f"{normalize_public_storage_base_url(public_base_url)}/{normalize_storage_key(object_key)}"
    )


def build_published_poster_url(
    file_path: str | None,
    *,
    storage_dir: str,
    allowed_public_base_urls: Sequence[str],
    logger: logging.Logger | None = None,
    local_route_prefix: str = LOCAL_POSTER_ROUTE_PREFIX,
) -> str:
    """
    Resolve a stored poster path into a public URL or runtime route.

    Hosted URLs must match one of the allowlisted public bases. Bare object
    keys become ``{public_base}/<key>`` when a public base is configured (the
    posters bucket is served by the CDN); otherwise they fall back to
    ``/api/posters/<key>`` for local development.
    """
    if not file_path:
        return ""

    if file_path.startswith(("http://", "https://")):
        if is_public_storage_url_allowed(file_path, allowed_public_base_urls):
            return file_path
        if logger is not None:
            logger.warning("Rejected unexpected published storage URL: %s", file_path)
        return ""

    base_dir_raw = Path(storage_dir)
    base_dir = base_dir_raw.resolve()
    path = Path(file_path)

    try:
        if path.is_absolute():
            resolved = path.resolve()
            relative = resolved.relative_to(base_dir)
        else:
            normalized = Path(os.path.normpath(file_path))
            relative = _strip_base_dir_prefix(normalized, base_dir_raw)

        safe_key = normalize_storage_key(relative.as_posix())
    except (ValueError, RuntimeError) as exc:
        if logger is not None:
            logger.warning("Invalid poster path for URL generation: %s", exc)
        return ""

    if allowed_public_base_urls:
        return build_public_storage_url(allowed_public_base_urls[0], safe_key)

    return f"{local_route_prefix}/{safe_key}"


def _strip_base_dir_prefix(relative_path: Path, base_dir_raw: Path) -> Path:
    base_parts = Path(os.path.normpath(base_dir_raw)).parts
    if relative_path.parts[: len(base_parts)] == base_parts:
        return Path(*relative_path.parts[len(base_parts) :])
    return relative_path
