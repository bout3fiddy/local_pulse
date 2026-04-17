"""Shared runtime primitives for public FastAPI apps.

TODO(wp-14): Retire when the TS port replaces this Python runtime primitive.
"""

from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import urlparse

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import RedirectResponse, Response

HeadersBuilder = Callable[[Request], dict[str, str]]
ResponseBuilder = Callable[[Path], Response]


class CanonicalHostMiddleware(BaseHTTPMiddleware):
    """301-redirect requests from non-canonical host to the canonical one.

    For example, redirect ``www.localpulse.nl`` → ``localpulse.nl`` (or vice
    versa).  The canonical hostname is derived from the ``SITE_URL`` setting.
    """

    def __init__(
        self,
        app,
        *,
        site_url: str,
        exempt_paths: tuple[str, ...] = ("/health",),
    ) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        parsed_site = urlparse(site_url)
        self._canonical_host = parsed_site.hostname or ""
        self._canonical_scheme = parsed_site.scheme or "https"
        self._exempt_paths = exempt_paths

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.url.path in self._exempt_paths:
            return await call_next(request)

        request_host = (request.headers.get("host") or "").split(":")[0].lower()
        if self._canonical_host and request_host and request_host != self._canonical_host:
            target_url = request.url.replace(
                hostname=self._canonical_host,
                scheme=self._canonical_scheme,
            )
            return RedirectResponse(url=str(target_url), status_code=301)
        return await call_next(request)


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
