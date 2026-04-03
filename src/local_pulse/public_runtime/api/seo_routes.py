"""Server-rendered SEO routes (non-Astro baseline)."""

import html
import logging
import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from starlette.responses import Response

from local_pulse.public_runtime.api.route_constants import SEO_CACHE_CONTROL
from local_pulse.public_runtime.config import get_settings
from local_pulse.public_runtime.database import db
from local_pulse.public_runtime.models import EventDetail
from local_pulse.public_runtime.services.indexnow_service import (
    get_indexnow_key,
    get_indexnow_key_path,
)
from local_pulse.public_runtime.services.seo_event_lookup_service import load_event_detail_by_slug
from local_pulse.public_runtime.services.seo_metadata_service import build_event_page_metadata
from local_pulse.public_runtime.services.seo_url_service import (
    build_event_path_from_search_blob,
    to_absolute_url,
)
from local_pulse.public_runtime.utils import event_expiration
from local_pulse.public_runtime.utils.json_object_coercion import coerce_json_object

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()

SITEMAP_CACHE_CONTROL = "public, max-age=60, stale-while-revalidate=120"
ROBOTS_CACHE_CONTROL = "public, max-age=3600"
INDEXNOW_KEY_CACHE_CONTROL = "public, max-age=300"
SITEMAP_MAX_URLS = 50_000
SITEMAP_MEDIA_TYPE = "application/xml"
INDEXNOW_KEY_ROUTE_PATH = get_indexnow_key_path()
FRONTEND_INDEX_FILENAME = "index.html"
SITE_NAME = "Local Pulse"
TITLE_TAG_REGEX = re.compile(r"<title>.*?</title>", re.IGNORECASE | re.DOTALL)
META_DESCRIPTION_TAG_REGEX = re.compile(
    r"""<meta\s+name=["']description["']\s+content=["'][^"']*["']\s*/?>""",
    re.IGNORECASE,
)
HEAD_CLOSE_TAG_REGEX = re.compile(r"</head>", re.IGNORECASE)
OG_META_TAG_REGEX = re.compile(
    r"""<meta\s+property=["']og:[^"']*["'][^>]*/?>""",
    re.IGNORECASE,
)
TWITTER_META_TAG_REGEX = re.compile(
    r"""<meta\s+name=["']twitter:[^"']*["'][^>]*/?>""",
    re.IGNORECASE,
)
CANONICAL_LINK_TAG_REGEX = re.compile(
    r"""<link\s+rel=["']canonical["'][^>]*/?>""",
    re.IGNORECASE,
)
WEBSITE_JSONLD_REGEX = re.compile(
    r"""<script\s+type=["']application/ld\+json["']>[^<]*"@type"\s*:\s*"WebSite"[^<]*</script>""",
    re.IGNORECASE,
)
BASELINE_OG_COMMENT_REGEX = re.compile(
    r"""<!--\s*Baseline\s+OG\s*/\s*Twitter\s+tags\b[^>]*-->""",
    re.IGNORECASE,
)


def _strip_baseline_seo_tags(document: str) -> str:
    """Remove baseline OG/Twitter/canonical/WebSite JSON-LD tags before injecting event-specific ones."""
    document = OG_META_TAG_REGEX.sub("", document)
    document = TWITTER_META_TAG_REGEX.sub("", document)
    document = CANONICAL_LINK_TAG_REGEX.sub("", document)
    document = WEBSITE_JSONLD_REGEX.sub("", document)
    return document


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
    return coerce_json_object(raw_value, field_name="search_blob")


def _escape_json_ld_for_script_tag(json_ld: str) -> str:
    """Escape JSON-LD so attacker input cannot terminate the script tag."""
    return (
        json_ld.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def escape_json_ld_for_script_tag(json_ld: str) -> str:
    """Public wrapper for JSON-LD script escaping shared across runtime routes."""
    return _escape_json_ld_for_script_tag(json_ld)


@lru_cache(maxsize=8)
def _read_frontend_index_html(index_path: str, modified_at_ns: int) -> str:
    """Read frontend shell HTML with cache invalidation on file mtime."""
    _ = modified_at_ns
    return Path(index_path).read_text(encoding="utf-8")


def render_frontend_index_with_head_snippet(
    index_path: Path,
    snippet: str,
    *,
    strip_baseline_seo: bool = False,
) -> str:
    """Read a frontend shell file and inject additional tags before </head>."""
    stat = index_path.stat()
    document = _read_frontend_index_html(str(index_path), stat.st_mtime_ns)
    if strip_baseline_seo:
        document = _strip_baseline_seo_tags(document)
    return _insert_before_head_close(document, snippet)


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


def _render_event_page_html(metadata: dict[str, object], *, noindex: bool = False) -> str:
    title = str(metadata["title"])
    description = str(metadata["description"])
    canonical_url = str(metadata["canonical_url"])
    image_url = metadata.get("image_url")
    image_width = metadata.get("image_width")
    image_height = metadata.get("image_height")
    image_alt = str(metadata["image_alt"])
    json_ld = metadata.get("json_ld")

    page_html = _load_frontend_index_html()
    page_html = _strip_baseline_seo_tags(page_html)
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

    head_tags: list[str] = []
    if noindex:
        head_tags.append('<meta name="robots" content="noindex, nofollow" />')
    head_tags.extend(
        [
            f'<link rel="canonical" href="{canonical_url_escaped}" />',
            '<meta property="og:type" content="event" />',
            f'<meta property="og:title" content="{html.escape(title, quote=True)}" />',
            f'<meta property="og:description" content="{html.escape(description, quote=True)}" />',
            f'<meta property="og:url" content="{canonical_url_escaped}" />',
            f'<meta property="og:site_name" content="{html.escape(SITE_NAME, quote=True)}" />',
            f'<meta name="twitter:title" content="{html.escape(title, quote=True)}" />',
            f'<meta name="twitter:description" content="{html.escape(description, quote=True)}" />',
        ]
    )
    if image_url_escaped:
        head_tags.extend(
            [
                '<meta name="twitter:card" content="summary_large_image" />',
                f'<meta property="og:image" content="{image_url_escaped}" />',
                f'<meta property="og:image:alt" content="{image_alt_escaped}" />',
            ]
        )
        if image_width and image_height:
            head_tags.extend(
                [
                    f'<meta property="og:image:width" content="{int(image_width)}" />',
                    f'<meta property="og:image:height" content="{int(image_height)}" />',
                ]
            )
        head_tags.extend(
            [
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

    snippet = "\n".join(head_tags)
    # Place OG tags where the baseline comment was (early in <head>, before
    # CSS/JS) so social-media crawlers see them without parsing the full
    # document.  Fall back to </head> insertion if the comment is absent.
    if BASELINE_OG_COMMENT_REGEX.search(page_html):
        return BASELINE_OG_COMMENT_REGEX.sub(lambda _: snippet, page_html, count=1)
    return _insert_before_head_close(page_html, snippet)


async def _load_event_detail(city_slug: str | None, event_slug: str) -> EventDetail | None:
    return await load_event_detail_by_slug(city_slug, event_slug)


_EVENT_NOT_FOUND_HTML = (
    "<!DOCTYPE html><html><head><title>Event Not Found</title></head>"
    "<body><h1>404 - Event Not Found</h1>"
    "<p>The event you're looking for doesn't exist or has been removed.</p>"
    "<a href='/'>Back to homepage</a></body></html>"
)


def _is_event_expired(event_detail: EventDetail) -> bool:
    """Check if an event is past its expiration grace period."""
    return event_expiration.is_event_expired(
        event_detail.event.event_datetime,
        event_detail.event.event_datetimes,
    )


async def _render_event_detail_response(
    request: Request,
    *,
    city_slug: str | None,
    event_slug: str,
) -> Response:
    event_detail = await _load_event_detail(city_slug, event_slug)
    if event_detail is None:
        return HTMLResponse(content=_EVENT_NOT_FOUND_HTML, status_code=404)
    metadata = build_event_page_metadata(event_detail)

    canonical_path = str(metadata["canonical_path"])
    if _normalize_request_path(request.url.path) != _normalize_request_path(canonical_path):
        return RedirectResponse(url=canonical_path, status_code=308)

    expired = _is_event_expired(event_detail)
    html_doc = _render_event_page_html(metadata, noindex=expired)
    response = HTMLResponse(content=html_doc)
    response.headers["Cache-Control"] = SEO_CACHE_CONTROL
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


@router.get("/sitemap.xml", include_in_schema=False)
async def sitemap_xml() -> Response:
    """Primary dynamic sitemap for current small-site URL volume."""
    rows = await db.get_sitemap_events(limit=SITEMAP_MAX_URLS, offset=0)

    entries: list[tuple[str, str | None]] = []
    for row in rows:
        poster_id = str(row["poster_id"])
        search_blob = _coerce_search_blob(row.get("search_blob"))
        venue_google_places = _coerce_search_blob(row.get("venue_google_places_text"))
        path = build_event_path_from_search_blob(
            poster_id=poster_id,
            search_blob=search_blob,
            venue_google_places=venue_google_places,
        )

        lastmod_raw = row.get("lastmod")
        lastmod = _format_lastmod(lastmod_raw if isinstance(lastmod_raw, datetime) else None)
        entries.append((to_absolute_url(path), lastmod))

    xml = _build_urlset_xml(entries)
    response = Response(content=xml, media_type=SITEMAP_MEDIA_TYPE)
    response.headers["Cache-Control"] = SITEMAP_CACHE_CONTROL
    return response
