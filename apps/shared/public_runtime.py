"""Shared runtime primitives for public FastAPI apps."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

HeadersBuilder = Callable[[Request], dict[str, str]]
ResponseBuilder = Callable[[Path], Response]


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Reusable middleware that applies runtime security headers."""

    def __init__(
        self,
        app,  # type: ignore[no-untyped-def]
        *,
        headers_builder: HeadersBuilder,
        static_cache_prefixes: tuple[str, ...] = (),
        static_cache_control: str | None = None,
    ) -> None:
        super().__init__(app)
        self._headers_builder = headers_builder
        self._static_cache_prefixes = static_cache_prefixes
        self._static_cache_control = static_cache_control

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)

        for header, value in self._headers_builder(request).items():
            response.headers[header] = value

        if (
            self._static_cache_control
            and self._static_cache_prefixes
            and request.url.path.startswith(self._static_cache_prefixes)
            and "Cache-Control" not in response.headers
        ):
            response.headers["Cache-Control"] = self._static_cache_control

        return response


def resolve_asset_path(dist_dir: Path, request_path: str) -> Path | None:
    """Resolve requested asset path while preventing path traversal."""
    root = dist_dir.resolve()
    candidate = (dist_dir / request_path).resolve(strict=False)
    if not candidate.is_relative_to(root):
        return None
    return candidate


def is_reserved_spa_path(full_path: str, *, reserved_roots: set[str]) -> bool:
    """Check whether a path belongs to reserved API/docs routes."""
    normalized = full_path.strip("/")
    if not normalized:
        return False
    if normalized in reserved_roots:
        return True
    top_level = normalized.split("/", 1)[0]
    return top_level in reserved_roots


def resolve_spa_fallback_response(
    *,
    full_path: str,
    dist_dir: Path,
    index_filename: str,
    reserved_roots: set[str],
    asset_response_builder: ResponseBuilder,
    index_response_builder: ResponseBuilder,
    not_found_detail: str = "Not found",
    reject_missing_dotted_paths: bool = False,
) -> Response:
    """Serve static assets when present, otherwise SPA index fallback."""
    if is_reserved_spa_path(full_path, reserved_roots=reserved_roots):
        raise HTTPException(status_code=404, detail=not_found_detail)

    candidate = resolve_asset_path(dist_dir, full_path)
    if candidate is None:
        raise HTTPException(status_code=404, detail=not_found_detail)
    if candidate.is_file():
        return asset_response_builder(candidate)

    if reject_missing_dotted_paths and "." in Path(full_path).name:
        raise HTTPException(status_code=404, detail=not_found_detail)

    return index_response_builder(dist_dir / index_filename)
