"""Server-rendered SEO routes (non-Astro baseline)."""

from __future__ import annotations

import html
import json
import logging
import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from starlette.responses import Response

from apps.frontend.config import get_settings
from apps.frontend.database import db
from apps.frontend.models import EventDetail
from apps.frontend.services.indexnow_service import get_indexnow_key, get_indexnow_key_path
from apps.frontend.services.seo_metadata_service import build_event_page_metadata
from apps.frontend.services.seo_url_service import (
    build_event_path,
    build_event_slug,
    to_absolute_url,
)
from apps.frontend.services.slug_service import create_slug

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()

SEO_PAGE_CACHE_CONTROL = "public, max-age=300, stale-while-revalidate=3600"
SITEMAP_CACHE_CONTROL = "public, max-age=60, stale-while-revalidate=120"
ROBOTS_CACHE_CONTROL = "public, max-age=3600"
INDEXNOW_KEY_CACHE_CONTROL = "public, max-age=300"
SITEMAP_MAX_URLS = 50_000
SITEMAP_MEDIA_TYPE = "application/xml"
INDEXNOW_KEY_ROUTE_PATH = get_indexnow_key_path()
FRONTEND_INDEX_FILENAME = "index.html"
TITLE_TAG_REGEX = re.compile(r"<title>.*?</title>", re.IGNORECASE | re.DOTALL)
META_DESCRIPTION_TAG_REGEX = re.compile(
    r"""<meta\s+name=["']description["']\s+content=["'][^"']*["']\s*/?>""",
    re.IGNORECASE,
)
HEAD_CLOSE_TAG_REGEX = re.compile(r"</head>", re.IGNORECASE)


def _normalize_request_path(path: str) -> str:
    if path.endswith("/") and path != "/":
        return path[:-1]
    return path


def _format_lastmod(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _build_urlset_xml(entries: list[tuple[str, str | None]]) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for loc, lastmod in entries:
        lines.append("  <url>")
        lines.append(f"    <loc>{html.escape(loc, quote=True)}</loc>")
        if lastmod:
            lines.append(f"    <lastmod>{html.escape(lastmod, quote=True)}</lastmod>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines)


def _coerce_search_blob(raw_value: Any) -> dict[str, Any] | None:
    if isinstance(raw_value, dict):
        return raw_value
    if isinstance(raw_value, str):
        try:
            parsed = json.loads(raw_value)
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def _build_event_path_from_search_blob(poster_id: str, search_blob: dict[str, Any] | None) -> str:
    title: str | None = None
    city_slug: str | None = None

    if search_blob:
        raw_title = search_blob.get("title")
        if isinstance(raw_title, str) and raw_title.strip():
            title = raw_title.strip()

        raw_city = search_blob.get("venue_city")
        if isinstance(raw_city, str) and raw_city.strip():
            city_slug = create_slug(raw_city.strip()) or None

    event_slug = build_event_slug(title, poster_id)
    return build_event_path(city_slug=city_slug, event_slug=event_slug)


def _escape_json_ld_for_script_tag(json_ld: str) -> str:
    """Escape JSON-LD so attacker input cannot terminate the script tag."""
    return (
        json_ld.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


@lru_cache(maxsize=8)
def _read_frontend_index_html(index_path: str, modified_at_ns: int) -> str:
    """Read frontend shell HTML with cache invalidation on file mtime."""
    _ = modified_at_ns
    return Path(index_path).read_text(encoding="utf-8")


def _load_frontend_index_html() -> str:
    index_path = Path(settings.frontend_dist_dir) / FRONTEND_INDEX_FILENAME
    try:
        stat = index_path.stat()
    except OSError as exc:
        logger.error("Frontend index not available at %s: %s", index_path, exc)
        raise HTTPException(status_code=503, detail="Frontend unavailable") from exc
    return _read_frontend_index_html(str(index_path), stat.st_mtime_ns)


def _insert_before_head_close(document: str, snippet: str) -> str:
    if not snippet:
        return document
    if HEAD_CLOSE_TAG_REGEX.search(document):
        return HEAD_CLOSE_TAG_REGEX.sub(lambda _: f"{snippet}\n</head>", document, count=1)
    return f"{snippet}\n{document}"


def _replace_or_insert_tag(document: str, pattern: re.Pattern[str], replacement: str) -> str:
    if pattern.search(document):
        return pattern.sub(lambda _: replacement, document, count=1)
    return _insert_before_head_close(document, replacement)


def _render_event_page_html(metadata: dict[str, object]) -> str:
    title = str(metadata["title"])
    description = str(metadata["description"])
    canonical_url = str(metadata["canonical_url"])
    image_url = metadata.get("image_url")
    image_alt = str(metadata["image_alt"])
    json_ld = metadata.get("json_ld")

    page_html = _load_frontend_index_html()
    page_html = _replace_or_insert_tag(
        page_html,
        TITLE_TAG_REGEX,
        f"<title>{html.escape(title)} | Local Pulse</title>",
    )
    page_html = _replace_or_insert_tag(
        page_html,
        META_DESCRIPTION_TAG_REGEX,
        f'<meta name="description" content="{html.escape(description, quote=True)}" />',
    )

    canonical_url_escaped = html.escape(canonical_url, quote=True)
    image_url_escaped = html.escape(str(image_url), quote=True) if image_url else None
    image_alt_escaped = html.escape(image_alt, quote=True)

    head_tags = [
        f'<link rel="canonical" href="{canonical_url_escaped}" />',
        '<meta property="og:type" content="event" />',
        f'<meta property="og:title" content="{html.escape(title, quote=True)}" />',
        f'<meta property="og:description" content="{html.escape(description, quote=True)}" />',
        f'<meta property="og:url" content="{canonical_url_escaped}" />',
        f'<meta name="twitter:title" content="{html.escape(title, quote=True)}" />',
        f'<meta name="twitter:description" content="{html.escape(description, quote=True)}" />',
    ]
    if image_url_escaped:
        head_tags.extend(
            [
                '<meta name="twitter:card" content="summary_large_image" />',
                f'<meta property="og:image" content="{image_url_escaped}" />',
                f'<meta property="og:image:alt" content="{image_alt_escaped}" />',
                f'<meta name="twitter:image" content="{image_url_escaped}" />',
                f'<meta name="twitter:image:alt" content="{image_alt_escaped}" />',
            ]
        )
    else:
        head_tags.append('<meta name="twitter:card" content="summary" />')

    if isinstance(json_ld, str):
        head_tags.append(
            f'<script type="application/ld+json">{_escape_json_ld_for_script_tag(json_ld)}</script>'
        )

    return _insert_before_head_close(page_html, "\n".join(head_tags))


async def _load_event_detail(city_slug: str | None, event_slug: str) -> EventDetail:
    event_detail = await db.get_event_by_slug(city_slug or "", event_slug)
    if event_detail:
        return event_detail

    # Graceful fallback for city mismatches by resolving the event without city guard.
    if city_slug:
        fallback = await db.get_event_by_slug("", event_slug)
        if fallback:
            return fallback

    raise HTTPException(status_code=404, detail="Event not found")


async def _render_event_detail_response(
    request: Request,
    *,
    city_slug: str | None,
    event_slug: str,
) -> Response:
    event_detail = await _load_event_detail(city_slug, event_slug)
    metadata = build_event_page_metadata(event_detail)

    canonical_path = str(metadata["canonical_path"])
    if _normalize_request_path(request.url.path) != _normalize_request_path(canonical_path):
        return RedirectResponse(url=canonical_path, status_code=308)

    html_doc = _render_event_page_html(metadata)
    response = HTMLResponse(content=html_doc)
    response.headers["Cache-Control"] = SEO_PAGE_CACHE_CONTROL
    return response


@router.get("/events/e/{event_slug}", include_in_schema=False)
@router.get("/events/e/{event_slug}/", include_in_schema=False)
async def seo_event_detail_without_city(request: Request, event_slug: str) -> Response:
    """Canonical event page fallback for unknown city slugs."""
    return await _render_event_detail_response(request, city_slug=None, event_slug=event_slug)


@router.get("/events/{city_slug}/e/{event_slug}", include_in_schema=False)
@router.get("/events/{city_slug}/e/{event_slug}/", include_in_schema=False)
async def seo_event_detail_with_city(request: Request, city_slug: str, event_slug: str) -> Response:
    """Canonical event page route with city-scoped path."""
    return await _render_event_detail_response(request, city_slug=city_slug, event_slug=event_slug)


@router.get("/robots.txt", include_in_schema=False)
async def robots_txt() -> Response:
    """Serve robots policy with sitemap reference."""
    sitemap_url = to_absolute_url("/sitemap.xml")
    content = "\n".join(
        [
            "User-agent: *",
            "Allow: /events/",
            "Disallow: /api/",
            "Disallow: /admin/",
            "Disallow: /drafts/",
            "Disallow: /upload",
            "Disallow: /search",
            f"Sitemap: {sitemap_url}",
            "",
        ]
    )
    response = PlainTextResponse(content=content)
    response.headers["Cache-Control"] = ROBOTS_CACHE_CONTROL
    return response


@router.get(INDEXNOW_KEY_ROUTE_PATH, include_in_schema=False)
async def indexnow_key_file() -> Response:
    """Serve IndexNow key verification file when configured."""
    key = get_indexnow_key()
    if not key:
        raise HTTPException(status_code=404, detail="Not found")

    response = PlainTextResponse(content=f"{key}\n")
    response.headers["Cache-Control"] = INDEXNOW_KEY_CACHE_CONTROL
    return response


@router.get("/sitemap-index.xml", include_in_schema=False)
async def sitemap_index() -> Response:
    """Compatibility redirect to primary sitemap endpoint."""
    return RedirectResponse(url="/sitemap.xml", status_code=307)


@router.get("/sitemap.xml", include_in_schema=False)
async def sitemap_xml() -> Response:
    """Primary dynamic sitemap for current small-site URL volume."""
    rows = await db.get_sitemap_events(limit=SITEMAP_MAX_URLS, offset=0)

    entries: list[tuple[str, str | None]] = []
    for row in rows:
        poster_id = str(row["poster_id"])
        search_blob = _coerce_search_blob(row.get("search_blob"))
        path = _build_event_path_from_search_blob(poster_id, search_blob)

        lastmod_raw = row.get("lastmod")
        lastmod = _format_lastmod(lastmod_raw if isinstance(lastmod_raw, datetime) else None)
        entries.append((to_absolute_url(path), lastmod))

    xml = _build_urlset_xml(entries)
    response = Response(content=xml, media_type=SITEMAP_MEDIA_TYPE)
    response.headers["Cache-Control"] = SITEMAP_CACHE_CONTROL
    return response


@router.get("/sitemaps/events-{shard}.xml", include_in_schema=False)
async def sitemap_events_shard(shard: int) -> Response:
    """Compatibility redirect from legacy shard endpoints."""
    if shard < 1:
        raise HTTPException(status_code=404, detail="Sitemap shard not found")
    return RedirectResponse(url="/sitemap.xml", status_code=307)
