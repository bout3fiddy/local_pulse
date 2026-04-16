"""Synchronous publish service for the "Create draft" flow.

Runs inside the ``POST /api/drafts/{draft_id}/publish`` HTTP handler:

    1. validate ``EventDraftData`` (Pydantic)
    2. normalize tags
    3. metadata-first dedupe via ``StructuredDedupeService``
    5. inside one DB transaction:
       - upsert ``posters`` (text_hash on the primary media bytes)
       - re-parent ``poster_draft_media`` rows into ``poster_media``
       - insert ``events`` row with all user-supplied fields
       - write ``posters.search_blob`` from the structured data
    6. delete the draft, return ``{poster_id, event_url}``
"""

import asyncio
import hashlib
import html
import json
import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID

import asyncpg
from pydantic import ValidationError

from local_pulse.ingestion.core.event_draft_data import EntityDraft, EventDraftData
from local_pulse.ingestion.core.structured_dedupe_service import StructuredDedupeService
from local_pulse.ingestion.core.types import IngestionMetadata
from local_pulse.pipeline.search_blob_models import SearchBlob
from local_pulse.shared.poster_media_columns import (
    poster_media_insert_columns_sql,
    poster_media_insert_placeholders_sql,
)
from local_pulse.shared.settings import settings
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
        dedupe_service: StructuredDedupeService | None = None,
    ) -> None:
        self._db_pool = db_pool
        self._storage = storage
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
        """Run the full publish pipeline for the given draft.

        The write transaction opens first, takes ``SELECT ... FOR UPDATE`` on
        the draft row, and reads the draft payload + media rows under that
        lock. Dedupe and all writes then run inside the same transaction, so
        two concurrent publishes of the same draft cannot both succeed and
        a PATCH to the draft racing with publish cannot cause us to publish
        stale data.
        """
        # Destination-bucket keys successfully promoted from the drafts
        # bucket. The outer try/except uses this as a cleanup ledger so a
        # rolled-back publish does not leave orphan objects in the posters
        # bucket pointing at no ``poster_media`` row.
        promoted_keys: list[str] = []
        try:
            async with self._db_pool.acquire() as conn, conn.transaction():
                draft = await self._load_locked_draft(
                    conn, draft_id=draft_id, user_email=user_email
                )
                data = self._validate_event_data(draft.event_data)
                normalized_tags = normalize_tags(data.tags)

                # R2 download happens under the draft lock. The lock scope is
                # one row of ``poster_drafts`` so it only blocks concurrent
                # publishes of the same draft, not unrelated traffic.
                primary_image_bytes: bytes | None = None
                try:
                    primary_image_bytes = await self._fetch_primary_media_bytes(
                        draft.primary_media_path
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Failed to load primary draft media: %s", exc)

                if primary_image_bytes is not None:
                    content_hash = hashlib.sha256(primary_image_bytes).hexdigest()
                else:
                    # Local dev without R2: derive hash from the storage path so
                    # the poster row still gets a stable unique key.
                    content_hash = hashlib.sha256(draft.primary_media_path.encode()).hexdigest()

                metadata = self._build_ingestion_metadata(data, draft.user_email)
                duplicate = await self._dedupe_service.find_best_match(metadata, conn=conn)
                if duplicate is not None:
                    raise DuplicateEventError(
                        "Duplicate event detected",
                        details={
                            "poster_id": duplicate.poster_id,
                            "similarity": duplicate.similarity,
                        },
                    )

                user_urls = [e.url for e in data.embed_urls if e.url] or None
                poster_id = await self._upsert_poster(
                    conn,
                    draft=draft,
                    content_hash=content_hash,
                    tags=normalized_tags,
                    user_provided_urls=user_urls,
                )
                await self._reparent_media(
                    conn,
                    draft=draft,
                    poster_id=poster_id,
                    promoted_sink=promoted_keys,
                )
                await self._insert_event(
                    conn,
                    poster_id=poster_id,
                    data=data,
                    tags=normalized_tags,
                )
                await self._insert_entities(conn, poster_id=poster_id, entities=data.entities)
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
        except BaseException:
            # The transaction either rolled back or never reached commit, but
            # the object-storage copies already finished — clean up the
            # destination bucket so we do not leak orphan objects. R2
            # ``delete_object`` is idempotent, so re-running this on a key
            # that was never promoted (or already deleted) is safe.
            dst_bucket = settings.r2_bucket_name
            if promoted_keys and dst_bucket:
                await self._best_effort_delete_objects(dst_bucket, promoted_keys)
            raise

        await self._cleanup_promoted_draft_originals(draft.media_rows)

        event_url = self._build_event_url(
            poster_id=poster_id,
            data=data,
        )
        return PublishResult(poster_id=poster_id, event_url=event_url)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _load_locked_draft(
        self,
        conn: asyncpg.Connection,
        *,
        draft_id: UUID,
        user_email: str,
    ) -> _DraftRow:
        """Acquire ``SELECT ... FOR UPDATE`` on the draft and read its state
        through the given transaction connection.

        Must be called inside an open transaction on ``conn``; the lock is
        held until the surrounding transaction commits or rolls back. Reading
        ``event_data`` + media rows under the same lock is what makes publish
        atomic with concurrent draft edits.
        """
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
                   sort_order, is_primary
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
        user_provided_urls: list[str] | None,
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
                published = TRUE,
                updated_at = NOW()
            RETURNING poster_id
            """,
            content_hash,
            draft.primary_media_path,
            timedelta(seconds=0),
            POSTER_STATUS_COMPILED,
            user_provided_urls,
            draft.event_data.get("venue_city") or draft.event_data.get("venue_name"),
            draft.event_data.get("ticketing_url"),
            draft.user_email,
        )
        if not row:
            raise PublishError("Failed to upsert poster")
        # Tags are stored on the events table, not the poster row.
        _ = tags
        return str(row["poster_id"])

    async def _reparent_media(
        self,
        conn: asyncpg.Connection,
        *,
        draft: _DraftRow,
        poster_id: str,
        promoted_sink: list[str],
    ) -> None:
        # The drafts bucket is private (signed URLs only). Promote each draft
        # object into the public posters bucket under the same key so the URL
        # builder can serve it via the CDN. The key in the DB stays bare —
        # ``build_poster_url`` knows to prefix the public base when configured.
        # ``promoted_sink`` collects the successfully-copied keys so the
        # ``publish`` caller can roll back destination-bucket objects if the
        # enclosing transaction fails.
        await self._promote_draft_media_objects(
            draft.media_rows,
            src_bucket=settings.drafts_bucket_name,
            dst_bucket=settings.r2_bucket_name,
            promoted_sink=promoted_sink,
        )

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

    @staticmethod
    def _iter_media_keys(media_rows: Iterable[asyncpg.Record]) -> list[str]:
        return [
            key
            for row in media_rows
            for key in (row.get("storage_path"), row.get("preview_path"))
            if key
        ]

    async def _promote_draft_media_objects(
        self,
        media_rows: tuple[asyncpg.Record, ...],
        *,
        src_bucket: str | None,
        dst_bucket: str | None,
        promoted_sink: list[str],
    ) -> None:
        """Copy each draft media object (original + preview) into the posters bucket.

        No-op when buckets are missing (local/test environments) or when the
        backend does not expose ``copy_object``. Copies run in parallel so
        the draft-row transaction lock is not held sequentially across N R2
        round-trips.

        Each successfully-copied key is appended to ``promoted_sink`` so the
        ``publish`` caller can roll back the destination-bucket objects if
        the enclosing transaction later fails (e.g. an ``executemany``, an
        event insert, or the draft delete raises).
        """
        copy_object = getattr(self._storage, "copy_object", None)
        if copy_object is None or not src_bucket or not dst_bucket or src_bucket == dst_bucket:
            return

        keys = self._iter_media_keys(media_rows)
        if not keys:
            return

        results = await asyncio.gather(
            *[copy_object(src_bucket, key, dst_bucket, key) for key in keys],
            return_exceptions=True,
        )
        failures: list[BaseException] = []
        for key, outcome in zip(keys, results, strict=True):
            if isinstance(outcome, BaseException):
                failures.append(outcome)
            else:
                promoted_sink.append(key)

        if failures:
            logger.warning(
                "Failed to promote draft media objects from %s to %s (%d of %d failed)",
                src_bucket,
                dst_bucket,
                len(failures),
                len(keys),
                exc_info=failures[0],
            )
            raise failures[0]

    async def _best_effort_delete_objects(self, bucket: str, keys: list[str]) -> None:
        """Best-effort delete ``keys`` from ``bucket``.

        Swallows per-key failures because the caller is already rolling back
        a transaction — we do not want a cleanup failure to mask the original
        error. R2 ``delete_object`` is idempotent, so re-deleting a key that
        was already removed (for example by the inline gather handler) is
        safe.
        """
        delete_object = getattr(self._storage, "delete_object", None)
        if delete_object is None or not keys:
            return

        results = await asyncio.gather(
            *[delete_object(bucket, key) for key in keys],
            return_exceptions=True,
        )
        for key, outcome in zip(keys, results, strict=True):
            if isinstance(outcome, BaseException):
                logger.warning(
                    "Failed to clean up promoted media object %s/%s: %s",
                    bucket,
                    key,
                    outcome,
                )

    async def _cleanup_promoted_draft_originals(
        self,
        media_rows: tuple[asyncpg.Record, ...],
    ) -> None:
        """Best-effort delete of drafts-bucket originals after successful publish.

        Runs outside the publish transaction — failures here are logged and
        swallowed because the DB and posters bucket are already consistent.
        Guard conditions mirror ``_promote_draft_media_objects`` so we never
        delete draft-bucket originals in environments where promotion was a
        no-op (missing ``copy_object``, missing buckets, etc.) — otherwise
        publish commits DB rows pointing at keys whose only copy we just
        deleted, yielding broken media URLs.
        """
        delete_object = getattr(self._storage, "delete_object", None)
        copy_object = getattr(self._storage, "copy_object", None)
        src_bucket = settings.drafts_bucket_name
        dst_bucket = settings.r2_bucket_name
        if (
            delete_object is None
            or copy_object is None
            or not src_bucket
            or not dst_bucket
            or src_bucket == dst_bucket
        ):
            return

        keys = self._iter_media_keys(media_rows)
        if not keys:
            return

        results = await asyncio.gather(
            *[delete_object(src_bucket, key) for key in keys],
            return_exceptions=True,
        )
        for key, outcome in zip(keys, results, strict=True):
            if isinstance(outcome, BaseException):
                logger.warning(
                    "Failed to delete promoted draft original %s/%s: %s",
                    src_bucket,
                    key,
                    outcome,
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
                $1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9::jsonb,
                $10, $11::jsonb, $12, $13, $14, $15, $16, TRUE
            )
            """,
            poster_id,
            data.title,
            data.description,
            list(data.description_paragraphs),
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
    async def _insert_entities(
        conn: asyncpg.Connection,
        *,
        poster_id: str,
        entities: list[EntityDraft],
    ) -> None:
        if not entities:
            return
        await conn.executemany(
            """
            INSERT INTO entities (poster_id, name, entity_type, description,
                event_role, links, sort_order)
            VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7)
            ON CONFLICT (poster_id, LOWER(TRIM(name)), entity_type)
            DO UPDATE SET description = EXCLUDED.description,
                event_role = EXCLUDED.event_role,
                links = EXCLUDED.links,
                sort_order = EXCLUDED.sort_order,
                updated_at = NOW()
            """,
            [
                (
                    poster_id,
                    entity.name,
                    entity.entity_type,
                    entity.description,
                    entity.event_role,
                    json.dumps([link.model_dump() for link in entity.links]),
                    idx,
                )
                for idx, entity in enumerate(entities)
            ],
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

        # Collect artist/participant names from both performers and entities
        seen = set(data.performers)
        artists = list(data.performers)
        for entity in data.entities:
            if entity.name not in seen:
                seen.add(entity.name)
                artists.append(entity.name)
        participants = artists

        full_text_parts = [data.title]
        if data.description:
            full_text_parts.append(data.description)
        for paragraph in data.description_paragraphs:
            full_text_parts.append(paragraph)
        for performer in data.performers:
            full_text_parts.append(performer)
        for entity in data.entities:
            full_text_parts.append(entity.name)
            if entity.description:
                full_text_parts.append(entity.description)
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

        def _clean(val: str | None) -> str | None:
            return html.unescape(val) if val else val

        blob = SearchBlob(
            title=_clean(data.title),
            date=date_str,
            time=time_str,
            event_datetime=primary_start.isoformat() if primary_start else None,
            event_datetimes=[d.isoformat() for d in data.all_starts()],
            venue_name=_clean(data.venue_name),
            venue_city=_clean(data.venue_city),
            artists=[_clean(a) or a for a in artists],
            participants=[_clean(p) or p for p in participants],
            tags=list(tags),
            event_type=_clean(data.event_type),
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
