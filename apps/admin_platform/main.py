"""Admin platform web application."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import FileResponse, Response

from apps.admin_platform.api import (
    analytics_routes,
    auth_routes,
    health_routes,
    poster_inspector_routes,
)
from apps.admin_platform.config import get_settings
from apps.admin_platform.database import db
from apps.shared.fastapi_app import configure_logging
from apps.shared.sentry_config import init_sentry


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security headers to admin responses."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)

        connect_sources = ["'self'"]
        supabase_origin = _supabase_origin(settings.supabase_url)
        if supabase_origin:
            connect_sources.append(supabase_origin)
        if settings.local_mode or settings.environment == "development":
            connect_sources.extend(["http://localhost:*", "ws://localhost:*"])
        connect_src = " ".join(connect_sources)
        img_src = "'self' data: https: blob:"

        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self'; "
            "style-src-attr 'unsafe-inline'; "
            f"img-src {img_src}; "
            f"connect-src {connect_src}; "
            "font-src 'self' data:;"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-XSS-Protection"] = "1; mode=block"

        return response


configure_logging()
logger = logging.getLogger(__name__)
init_sentry(service_name="admin_platform")

settings = get_settings()

if settings.cloud_run_service and not settings.analytics_admin_emails:
    raise RuntimeError("ANALYTICS_ADMIN_ALLOWLIST must be configured for admin platform")

dist_dir = Path(settings.admin_analytics_dist_dir)
ADMIN_ASSET_DIRS = ("assets", "fonts", "icons", "static")
ADMIN_INDEX_FILENAME = "index.html"

docs_enabled = settings.local_mode or settings.environment == "development"
app = FastAPI(
    title="Local Pulse Admin Platform",
    description="Admin analytics for Local Pulse",
    version="1.0.0",
    docs_url="/docs" if docs_enabled else None,
    redoc_url=None,
    openapi_url="/openapi.json" if docs_enabled else None,
)

app.add_middleware(SecurityHeadersMiddleware)

app.include_router(auth_routes.router)
app.include_router(analytics_routes.router)
app.include_router(health_routes.router)
app.include_router(poster_inspector_routes.router)

if dist_dir.exists():
    for asset_dir in ADMIN_ASSET_DIRS:
        asset_path = dist_dir / asset_dir
        if asset_path.exists():
            app.mount(
                f"/{asset_dir}", StaticFiles(directory=asset_path), name=f"{asset_dir}-assets"
            )
else:
    logger.warning("Admin dist directory not found: %s", dist_dir)


@app.on_event("startup")
async def startup() -> None:
    await db.connect()


@app.on_event("shutdown")
async def shutdown() -> None:
    await db.disconnect()


def _admin_file_response(file_path: Path) -> FileResponse:
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Admin asset not found")
    return FileResponse(file_path)


def _resolve_admin_asset_path(path: str) -> Path | None:
    root = dist_dir.resolve()
    candidate = (dist_dir / path).resolve(strict=False)
    if not candidate.is_relative_to(root):
        return None
    return candidate


def _supabase_origin(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}"


@app.get("/", include_in_schema=False)
async def admin_root() -> Response:
    return _admin_file_response(dist_dir / ADMIN_INDEX_FILENAME)


@app.get("/{full_path:path}", include_in_schema=False)
async def admin_spa_fallback(full_path: str) -> Response:
    normalized = full_path.rstrip("/")
    if normalized in {"api", "docs", "openapi.json", "redoc"} or full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not found")

    candidate = _resolve_admin_asset_path(full_path)
    if candidate and candidate.is_file():
        return FileResponse(candidate)
    return _admin_file_response(dist_dir / ADMIN_INDEX_FILENAME)
