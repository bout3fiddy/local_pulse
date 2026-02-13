"""Server-rendered SEO routes (non-Astro baseline)."""

from __future__ import annotations

import html
import json
import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from starlette.responses import Response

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

SEO_PAGE_CACHE_CONTROL = "public, max-age=300, stale-while-revalidate=3600"
SITEMAP_CACHE_CONTROL = "public, max-age=60, stale-while-revalidate=120"
ROBOTS_CACHE_CONTROL = "public, max-age=3600"
INDEXNOW_KEY_CACHE_CONTROL = "public, max-age=300"
SITEMAP_MAX_URLS = 50_000
SITEMAP_MEDIA_TYPE = "application/xml"
INDEXNOW_KEY_ROUTE_PATH = get_indexnow_key_path()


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


def _render_event_page_html(event_detail: EventDetail, metadata: dict[str, object]) -> str:
    title = str(metadata["title"])
    description = str(metadata["description"])
    canonical_url = str(metadata["canonical_url"])
    image_url = metadata.get("image_url")
    image_alt = str(metadata["image_alt"])
    event_datetime_iso = metadata.get("event_datetime_iso")
    event_datetime_display = metadata.get("event_datetime_display")
    venue_name = metadata.get("venue_name")
    venue_address = metadata.get("venue_address")
    ticket_url = metadata.get("ticket_url")
    json_ld = metadata.get("json_ld")
    performers = [str(name) for name in metadata.get("performers", [])]  # type: ignore[arg-type]

    heading = html.escape(title)
    description_escaped = html.escape(description)
    canonical_url_escaped = html.escape(canonical_url, quote=True)
    image_url_escaped = html.escape(str(image_url), quote=True) if image_url else None
    image_alt_escaped = html.escape(image_alt)
    datetime_iso_escaped = (
        html.escape(str(event_datetime_iso), quote=True) if event_datetime_iso else None
    )
    datetime_display_escaped = (
        html.escape(str(event_datetime_display)) if event_datetime_display else None
    )
    venue_name_escaped = html.escape(str(venue_name)) if venue_name else None
    venue_address_escaped = html.escape(str(venue_address)) if venue_address else None
    ticket_url_escaped = html.escape(str(ticket_url), quote=True) if ticket_url else None
    poster_text = html.escape(event_detail.poster.poster_text or "")

    performer_items = "".join(f"<li>{html.escape(name)}</li>" for name in performers)
    structured_data_tag = (
        f'<script type="application/ld+json">{_escape_json_ld_for_script_tag(json_ld)}</script>'
        if isinstance(json_ld, str)
        else ""
    )
    og_image_tag = (
        f'<meta property="og:image" content="{image_url_escaped}" />'
        f'<meta name="twitter:image" content="{image_url_escaped}" />'
        if image_url_escaped
        else ""
    )
    poster_image = (
        f'<img src="{image_url_escaped}" alt="{image_alt_escaped}" loading="eager" decoding="async" />'
        if image_url_escaped
        else ""
    )
    datetime_block = (
        f'<p class="event-meta"><strong>When:</strong> '
        f'<time datetime="{datetime_iso_escaped}">{datetime_display_escaped}</time></p>'
        if datetime_iso_escaped and datetime_display_escaped
        else ""
    )
    venue_block = (
        f'<p class="event-meta"><strong>Where:</strong> {venue_name_escaped}</p>'
        if venue_name_escaped
        else ""
    )
    address_block = (
        f'<p class="event-meta event-address">{venue_address_escaped}</p>'
        if venue_address_escaped and venue_address_escaped != venue_name_escaped
        else ""
    )
    ticket_block = (
        f'<p class="event-actions"><a class="button button-primary" href="{ticket_url_escaped}" rel="noopener noreferrer" target="_blank">Get Tickets</a></p>'
        if ticket_url_escaped
        else ""
    )
    performers_block = (
        f"<section><h2>Performers</h2><ul>{performer_items}</ul></section>"
        if performer_items
        else ""
    )
    poster_text_block = (
        f"<section><h2>About this event</h2><p>{poster_text}</p></section>" if poster_text else ""
    )

    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{heading} | Local Pulse</title>
    <meta name="description" content="{description_escaped}" />
    <link rel="canonical" href="{canonical_url_escaped}" />
    <meta property="og:type" content="event" />
    <meta property="og:title" content="{heading}" />
    <meta property="og:description" content="{description_escaped}" />
    <meta property="og:url" content="{canonical_url_escaped}" />
    {og_image_tag}
    <meta name="twitter:card" content="summary_large_image" />
    <meta name="twitter:title" content="{heading}" />
    <meta name="twitter:description" content="{description_escaped}" />
    {structured_data_tag}
    <style>
      :root {{
        color-scheme: light;
      }}
      body {{
        font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif;
        margin: 0;
        color: #1f2933;
        background: #f8fafc;
      }}
      main {{
        max-width: 880px;
        margin: 0 auto;
        padding: 2rem 1rem 3rem;
      }}
      h1 {{
        margin: 0 0 1rem;
        line-height: 1.2;
      }}
      img {{
        max-width: min(100%, 640px);
        border-radius: 10px;
        border: 1px solid #d9e2ec;
      }}
      .event-meta {{
        margin: 0.4rem 0;
      }}
      .event-address {{
        color: #486581;
      }}
      .event-actions {{
        margin-top: 1rem;
      }}
      .button {{
        display: inline-block;
        text-decoration: none;
        font-weight: 600;
        border-radius: 8px;
        padding: 0.65rem 1rem;
      }}
      .button-primary {{
        background: #0f9b8e;
        color: #fff;
      }}
      .button-secondary {{
        margin-left: 0.5rem;
        border: 1px solid #9fb3c8;
        color: #334e68;
      }}
      section {{
        margin-top: 1.25rem;
      }}
      ul {{
        margin: 0.5rem 0 0;
        padding-left: 1.2rem;
      }}
    </style>
  </head>
  <body>
    <main>
      <h1>{heading}</h1>
      {poster_image}
      {datetime_block}
      {venue_block}
      {address_block}
      <p>{description_escaped}</p>
      {ticket_block}
      <p class="event-actions">
        <a class="button button-secondary" href="/">Open in app</a>
      </p>
      {performers_block}
      {poster_text_block}
    </main>
  </body>
</html>
"""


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

    html_doc = _render_event_page_html(event_detail, metadata)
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
