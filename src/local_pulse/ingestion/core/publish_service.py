"""Synchronous publish service for the new "Create draft" flow.

Replaces the old multi-stage vision/copywriter/scrapers/ABSURD pipeline with
a single in-process pipeline that runs while the HTTP handler is open:

    1. validate ``EventDraftData`` (Pydantic)
    2. normalize tags
    3. run text safety + NSFW image safety in parallel (BEFORE the txn)
    4. metadata-first dedupe via ``StructuredDedupeService``
    5. inside one DB transaction:
       - upsert ``posters`` (text_hash on the primary media bytes)
       - re-parent ``poster_draft_media`` rows into ``poster_media``
       - insert ``events`` row with all user-supplied fields
       - write ``posters.search_blob`` from the structured data
    6. delete the draft, return ``{poster_id, event_url}``

The endpoint that calls this lives at
``POST /api/drafts/{draft_id}/publish`` (Phase 1 wires it up). For Phase 0
the service exists but no caller invokes it.
"""

import asyncio
import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID

import asyncpg
from pydantic import ValidationError

from local_pulse.ingestion.core.event_draft_data import EventDraftData
from local_pulse.ingestion.core.nsfw_image_checker import NsfwImageChecker
from local_pulse.ingestion.core.safety_moderator import SafetyModerator, SafetyVerdict
from local_pulse.ingestion.core.structured_dedupe_service import StructuredDedupeService
from local_pulse.ingestion.core.types import IngestionMetadata
from local_pulse.pipeline.compiler.search_blob._models import SearchBlob
from local_pulse.shared.poster_media_columns import (
    poster_media_insert_columns_sql,
    poster_media_insert_placeholders_sql,
)
from local_pulse.shared.tag_normalizer import normalize_tags

logger = logging.getLogger(__name__)


class PublishError(Exception):
    """Base class for publish failures with an HTTP-friendly status code."""

    status_code: int = 500
    error_code: str = "publish_error"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class DraftNotFoundError(PublishError):
    status_code = 404
    error_code = "draft_not_found"


class InvalidEventDataError(PublishError):
    status_code = 422
    error_code = "invalid_event_data"


class MissingDraftMediaError(PublishError):
    status_code = 422
    error_code = "missing_draft_media"


class SafetyRejectedError(PublishError):
    status_code = 400
    error_code = "safety_rejected"


class DuplicateEventError(PublishError):
    status_code = 409
    error_code = "duplicate_event"


@dataclass(frozen=True)
class PublishResult:
    poster_id: str
    event_url: str
    is_duplicate: bool = False


@dataclass(frozen=True)
class _DraftRow:
    draft_id: UUID
    user_email: str
    event_data: dict[str, Any]
    primary_media_path: str
    primary_media_type: str
    media_rows: tuple[asyncpg.Record, ...]


class PublishService:
    """Run the new synchronous publish path inside a single DB transaction."""

    def __init__(
        self,
        *,
        db_pool: asyncpg.Pool,
        storage,
        safety_moderator: SafetyModerator | None = None,
        nsfw_checker: NsfwImageChecker | None = None,
        dedupe_service: StructuredDedupeService | None = None,
    ) -> None:
        self._db_pool = db_pool
        self._storage = storage
        self._safety_moderator = safety_moderator or SafetyModerator()
        self._nsfw_checker = nsfw_checker or NsfwImageChecker()
        self._dedupe_service = dedupe_service or StructuredDedupeService(db_pool)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def publish(
        self,
        *,
        draft_id: UUID,
        user_email: str,
    ) -> PublishResult:
        """Run the full publish pipeline for the given draft."""
        draft = await self._load_and_lock_draft(draft_id=draft_id, user_email=user_email)
        try:
            data = self._validate_event_data(draft.event_data)
        except InvalidEventDataError:
            raise

        normalized_tags = normalize_tags(data.tags)

        primary_image_bytes: bytes | None = None
        try:
            primary_image_bytes = await self._fetch_primary_media_bytes(draft.primary_media_path)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed to load primary draft media: %s", exc)

        await self._run_safety_checks(data, primary_image_bytes)

        if primary_image_bytes is None:
            raise MissingDraftMediaError("Primary draft media is unavailable")

        content_hash = hashlib.sha256(primary_image_bytes).hexdigest()

        metadata = self._build_ingestion_metadata(data, draft.user_email)
        duplicate = await self._dedupe_service.find_best_match(metadata)
        if duplicate is not None:
            raise DuplicateEventError(
                "Duplicate event detected",
                details={"poster_id": duplicate.poster_id, "similarity": duplicate.similarity},
            )

        async with self._db_pool.acquire() as conn, conn.transaction():
            poster_id = await self._upsert_poster(
                conn,
                draft=draft,
                content_hash=content_hash,
                tags=normalized_tags,
            )
            await self._reparent_media(conn, draft=draft, poster_id=poster_id)
            await self._insert_event(
                conn,
                poster_id=poster_id,
                data=data,
                tags=normalized_tags,
            )
            search_blob = self._build_search_blob(
                data=data,
                tags=normalized_tags,
                ticketing_url=data.ticketing_url,
            )
            await conn.execute(
                """
                UPDATE posters
                SET search_blob = $1::jsonb,
                    updated_at = NOW()
                WHERE poster_id = $2
                """,
                json.dumps(search_blob),
                poster_id,
            )
            await conn.execute(
                "DELETE FROM poster_drafts WHERE id = $1",
                draft.draft_id,
            )

        event_url = self._build_event_url(
            poster_id=poster_id,
            data=data,
        )
        return PublishResult(poster_id=poster_id, event_url=event_url)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _load_and_lock_draft(
        self,
        *,
        draft_id: UUID,
        user_email: str,
    ) -> _DraftRow:
        async with self._db_pool.acquire() as conn, conn.transaction():
            row = await conn.fetchrow(
                """
                SELECT id, user_email, event_data
                FROM poster_drafts
                WHERE id = $1
                  AND user_email = $2
                FOR UPDATE
                """,
                draft_id,
                user_email,
            )
            if not row:
                raise DraftNotFoundError("Draft not found")

            media_rows = await conn.fetch(
                """
                SELECT id, draft_id, media_type, storage_path, preview_path,
                       sort_order, is_primary, width, height, duration_seconds
                FROM poster_draft_media
                WHERE draft_id = $1
                ORDER BY is_primary DESC, sort_order ASC, created_at ASC
                """,
                draft_id,
            )

        if not media_rows:
            raise MissingDraftMediaError("Draft has no media")

        primary_row = next((m for m in media_rows if m.get("is_primary")), media_rows[0])
        primary_path = primary_row.get("storage_path")
        if not primary_path:
            raise MissingDraftMediaError("Primary draft media has no storage_path")

        raw_event_data = row.get("event_data")
        if isinstance(raw_event_data, str):
            try:
                parsed = json.loads(raw_event_data)
            except json.JSONDecodeError as exc:
                raise InvalidEventDataError(
                    "Draft event_data is not valid JSON",
                    details={"error": str(exc)},
                ) from exc
        elif isinstance(raw_event_data, dict):
            parsed = raw_event_data
        else:
            raise InvalidEventDataError("Draft has no event_data")

        return _DraftRow(
            draft_id=row["id"],
            user_email=row["user_email"],
            event_data=parsed,
            primary_media_path=primary_path,
            primary_media_type=primary_row.get("media_type") or "image",
            media_rows=tuple(media_rows),
        )

    @staticmethod
    def _validate_event_data(raw: dict[str, Any]) -> EventDraftData:
        try:
            return EventDraftData.model_validate(raw)
        except ValidationError as exc:
            raise InvalidEventDataError(
                "Event data failed schema validation",
                details={"errors": exc.errors()},
            ) from exc

    async def _fetch_primary_media_bytes(self, storage_path: str) -> bytes | None:
        from local_pulse.shared.settings import settings

        # The drafts bucket holds raw bytes; the storage backend exposes
        # ``download_object`` for retrieval. Fall back to None if the backend
        # cannot serve the bytes (e.g. local dev mode without R2).
        download = getattr(self._storage, "download_object", None)
        if download is None:
            return None
        try:
            return await download(settings.drafts_bucket_name, storage_path)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed to download draft media bytes for %s: %s", storage_path, exc)
            return None

    async def _run_safety_checks(
        self,
        data: EventDraftData,
        image_bytes: bytes | None,
    ) -> None:
        text_task = asyncio.create_task(self._safety_moderator.check_text(data))
        image_task: asyncio.Task[SafetyVerdict] | None = None
        if image_bytes:
            image_task = asyncio.create_task(self._nsfw_checker.check(image_bytes))

        text_verdict = await text_task
        image_verdict: SafetyVerdict | None = None
        if image_task is not None:
            image_verdict = await image_task

        if not text_verdict.is_safe:
            raise SafetyRejectedError(
                "Event text failed safety moderation",
                details={
                    "field": "text",
                    "reason": text_verdict.reason or "unsafe",
                    "explanation": text_verdict.details or "",
                },
            )
        if image_verdict is not None and not image_verdict.is_safe:
            raise SafetyRejectedError(
                "Poster image failed safety moderation",
                details={
                    "field": "image",
                    "reason": image_verdict.reason or "unsafe",
                    "explanation": image_verdict.details or "",
                },
            )

    @staticmethod
    def _build_ingestion_metadata(
        data: EventDraftData,
        user_email: str,
    ) -> IngestionMetadata:
        urls: list[str] = []
        for embed in data.embed_urls:
            if embed.url:
                urls.append(embed.url)
        return IngestionMetadata(
            user_provided_urls=urls or None,
            location_hint=data.venue_city,
            venue_place_id=None,
            extra_context=None,
            ticketing_url=data.ticketing_url,
            event_title=data.title,
            event_datetime=data.primary_start(),
            venue_name=data.venue_name,
            venue_city=data.venue_city,
            uploaded_by=user_email,
        )

    async def _upsert_poster(
        self,
        conn: asyncpg.Connection,
        *,
        draft: _DraftRow,
        content_hash: str,
        tags: list[str],
    ) -> str:
        from local_pulse.shared.status_constants import POSTER_STATUS_COMPILED

        row = await conn.fetchrow(
            """
            INSERT INTO posters (
                text_hash,
                file_path,
                processing_date,
                total_processing_time,
                status,
                user_provided_urls,
                location_hint,
                ticketing_url,
                uploaded_by,
                published
            ) VALUES ($1, $2, NOW(), $3::interval, $4, $5, $6, $7, $8, TRUE)
            ON CONFLICT (text_hash) DO UPDATE SET
                file_path = EXCLUDED.file_path,
                user_provided_urls = EXCLUDED.user_provided_urls,
                location_hint = EXCLUDED.location_hint,
                ticketing_url = EXCLUDED.ticketing_url,
                status = EXCLUDED.status,
                uploaded_by = COALESCE(EXCLUDED.uploaded_by, posters.uploaded_by),
                published = TRUE,
                updated_at = NOW()
            RETURNING poster_id
            """,
            content_hash,
            draft.primary_media_path,
            timedelta(seconds=0),
            POSTER_STATUS_COMPILED,
            self._distinct_urls(draft) or None,
            draft.event_data.get("venue_city") or draft.event_data.get("venue_name"),
            draft.event_data.get("ticketing_url"),
            draft.user_email,
        )
        if not row:
            raise PublishError("Failed to upsert poster")
        # Tags are stored on the events table, not the poster row.
        _ = tags
        return str(row["poster_id"])

    @staticmethod
    def _distinct_urls(draft: _DraftRow) -> list[str]:
        urls: list[str] = []
        embeds = draft.event_data.get("embed_urls") or []
        if isinstance(embeds, list):
            for embed in embeds:
                if isinstance(embed, dict) and embed.get("url"):
                    urls.append(str(embed["url"]))
        return urls

    async def _reparent_media(
        self,
        conn: asyncpg.Connection,
        *,
        draft: _DraftRow,
        poster_id: str,
    ) -> None:
        # Phase 0 strategy: rewrite ownership in the DB without copying R2
        # objects. The path stays in the drafts bucket; a follow-up ticket
        # will copy objects to the published bucket if isolation matters.
        insert_sql = f"""
            INSERT INTO poster_media (
                {poster_media_insert_columns_sql()}
            ) VALUES ({poster_media_insert_placeholders_sql()})
        """
        rows = [
            (
                poster_id,
                row.get("media_type") or "image",
                row.get("storage_path"),
                row.get("preview_path"),
                int(row.get("sort_order") or 0),
                bool(row.get("is_primary")),
                row.get("width"),
                row.get("height"),
                row.get("duration_seconds"),
            )
            for row in draft.media_rows
        ]
        if rows:
            await conn.executemany(insert_sql, rows)

        # Drop the draft media rows so the cleanup path in delete_draft does
        # not try to remove the same R2 objects later.
        await conn.execute(
            "DELETE FROM poster_draft_media WHERE draft_id = $1",
            draft.draft_id,
        )

    async def _insert_event(
        self,
        conn: asyncpg.Connection,
        *,
        poster_id: str,
        data: EventDraftData,
        tags: list[str],
    ) -> None:
        ranges_payload = json.dumps(
            [
                {
                    "start": r.start.isoformat(),
                    "stop": r.stop.isoformat() if r.stop else None,
                }
                for r in data.event_datetime_ranges
            ]
        )
        pricing_payload: str | None = None
        if data.pricing is not None:
            pricing_payload = json.dumps(data.pricing.model_dump(exclude_none=True))
        embed_urls_payload = json.dumps([embed.model_dump() for embed in data.embed_urls])

        await conn.execute(
            """
            INSERT INTO events (
                poster_id,
                title,
                description,
                description_paragraphs,
                location,
                performers,
                event_datetime,
                event_datetimes,
                event_datetime_ranges,
                pricing,
                lineup_text,
                embed_urls,
                tags,
                event_type,
                is_cancelled,
                is_sold_out,
                is_postponed,
                is_safe
            ) VALUES (
                $1, $2, $3, $4, $5, $6, $7, $8, $9::jsonb, $10::jsonb,
                $11, $12::jsonb, $13, $14, $15, $16, $17, TRUE
            )
            """,
            poster_id,
            data.title,
            data.description,
            list(data.description_paragraphs),
            data.venue_name,
            list(data.performers),
            data.primary_start(),
            data.all_starts(),
            ranges_payload,
            pricing_payload,
            data.lineup_text,
            embed_urls_payload,
            tags,
            data.event_type,
            data.is_cancelled,
            data.is_sold_out,
            data.is_postponed,
        )

    @staticmethod
    def _build_search_blob(
        *,
        data: EventDraftData,
        tags: list[str],
        ticketing_url: str | None,
    ) -> dict[str, Any]:
        primary_start = data.primary_start()
        date_str = primary_start.date().isoformat() if primary_start else None
        time_str = primary_start.strftime("%H:%M") if primary_start else None
        full_text_parts = [data.title]
        if data.description:
            full_text_parts.append(data.description)
        for paragraph in data.description_paragraphs:
            full_text_parts.append(paragraph)
        for performer in data.performers:
            full_text_parts.append(performer)
        if data.lineup_text:
            full_text_parts.append(data.lineup_text)
        full_text_parts.extend(tags)
        if data.venue_name:
            full_text_parts.append(data.venue_name)
        if data.venue_city:
            full_text_parts.append(data.venue_city)
        if data.event_type:
            full_text_parts.append(data.event_type)
        full_text = " ".join(part for part in full_text_parts if part)

        blob = SearchBlob(
            title=data.title,
            date=date_str,
            time=time_str,
            event_datetime=primary_start.isoformat() if primary_start else None,
            event_datetimes=[d.isoformat() for d in data.all_starts()],
            venue_name=data.venue_name,
            venue_city=data.venue_city,
            artists=list(data.performers),
            participants=list(data.performers),
            tags=list(tags),
            event_type=data.event_type,
            is_recurring=False,
            recurrence_pattern=None,
            is_multi_day=len(data.event_datetime_ranges) > 1,
            ticketing_url=ticketing_url,
            full_text=full_text,
        )
        return blob.to_dict()

    @staticmethod
    def _build_event_url(*, poster_id: str, data: EventDraftData) -> str:
        """Build the canonical event URL for the published event.

        Inlined here so the publish path does not import
        ``public_runtime.services.seo_url_service`` (which loads runtime
        settings at module import time and would couple this module to a
        live database in tests). The slug helper itself is settings-free.
        """
        from local_pulse.public_runtime.services.slug_service import create_slug

        title_slug = create_slug((data.title or "").strip())
        event_slug = f"{title_slug}--{poster_id}" if title_slug else poster_id
        city_slug = create_slug((data.venue_city or "").strip()) or None
        if city_slug:
            return f"/events/{city_slug}/e/{event_slug}/"
        return f"/events/e/{event_slug}/"
