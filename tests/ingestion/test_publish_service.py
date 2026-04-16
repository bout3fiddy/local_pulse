"""Unit tests for the new PublishService.

These exercise the orchestration logic against fakes for the database, the
storage backend, the safety modules, and the dedupe service. End-to-end
coverage against a real Postgres lives in tests/ingestion/test_publish_e2e.py
(added in Phase 1 once the route is wired).
"""

import json
from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from local_pulse.ingestion.core.publish_service import (
    DraftNotFoundError,
    DuplicateEventError,
    InvalidEventDataError,
    PublishService,
)


def _draft_data() -> dict[str, Any]:
    return {
        "title": "Omar Souleyman",
        "venue_name": "Melkweg",
        "venue_city": "Amsterdam",
        "event_type": "concert",
        "tags": ["dabke", "techno", "ENERGETIC"],
        "description": "The dabketechno phenomenon returns.",
        "description_paragraphs": [],
        "performers": ["Omar Souleyman"],
        "lineup_text": "Featuring Omar Souleyman.",
        "ticketing_url": "https://example.com/tickets",
        "embed_urls": [],
        "is_cancelled": False,
        "is_sold_out": False,
        "is_postponed": False,
        "event_datetime_ranges": [
            {
                "start": datetime(2026, 5, 21, 20, 0, tzinfo=timezone.utc).isoformat(),
                "stop": datetime(2026, 5, 21, 23, 0, tzinfo=timezone.utc).isoformat(),
            }
        ],
    }


def _media_row(*, is_primary: bool = True) -> dict[str, Any]:
    return {
        "id": uuid4(),
        "draft_id": uuid4(),
        "media_type": "image",
        "storage_path": "users/abc/poster.jpg",
        "preview_path": None,
        "sort_order": 0,
        "is_primary": is_primary,
        "width": 800,
        "height": 1200,
        "duration_seconds": None,
    }


class _FakeConnection:
    """Mimics asyncpg connection methods used by PublishService."""

    def __init__(
        self,
        *,
        draft_row: dict[str, Any] | None,
        media_rows: list[dict[str, Any]],
        upsert_poster_id: str = "11111111-1111-1111-1111-111111111111",
    ) -> None:
        self._draft_row = draft_row
        self._media_rows = media_rows
        self._upsert_poster_id = upsert_poster_id
        self.executed_sql: list[tuple[str, tuple[Any, ...]]] = []
        self.executemany_sql: list[tuple[str, list[tuple[Any, ...]]]] = []
        self.call_log: list[dict[str, Any]] = []
        self.tx_depth = 0

    def _record(self, kind: str, sql: str) -> None:
        self.call_log.append({"kind": kind, "sql": sql, "in_tx": self.tx_depth > 0})

    async def fetchrow(self, sql: str, *args: Any) -> Any:
        self._record("fetchrow", sql)
        if "FROM poster_drafts" in sql and "FOR UPDATE" in sql:
            return self._draft_row
        if "INSERT INTO posters" in sql:
            return {"poster_id": self._upsert_poster_id}
        return None

    async def fetch(self, sql: str, *args: Any) -> list[dict[str, Any]]:
        self._record("fetch", sql)
        if "FROM poster_draft_media" in sql:
            return list(self._media_rows)
        return []

    async def execute(self, sql: str, *args: Any) -> None:
        self._record("execute", sql)
        self.executed_sql.append((sql, args))

    async def executemany(self, sql: str, args: list[tuple[Any, ...]]) -> None:
        self._record("executemany", sql)
        self.executemany_sql.append((sql, args))

    def transaction(self) -> "_FakeTxn":
        return _FakeTxn(self)


class _FakeTxn:
    def __init__(self, conn: _FakeConnection) -> None:
        self._conn = conn

    async def __aenter__(self) -> None:
        self._conn.tx_depth += 1
        return None

    async def __aexit__(self, *_args: Any) -> None:
        self._conn.tx_depth -= 1
        return None


class _FakePool:
    def __init__(self, conn: _FakeConnection) -> None:
        self._conn = conn

    def acquire(self) -> "_AcquireCtx":
        return _AcquireCtx(self._conn)


class _AcquireCtx:
    def __init__(self, conn: _FakeConnection) -> None:
        self._conn = conn

    async def __aenter__(self) -> _FakeConnection:
        return self._conn

    async def __aexit__(self, *_args: Any) -> None:
        return None


class _FakeStorage:
    def __init__(self, payload: bytes | None = b"poster image bytes") -> None:
        self._payload = payload
        self.copied: list[tuple[str, str, str, str]] = []
        self.deleted: list[tuple[str, str]] = []

    async def download_object(self, _bucket: str, _path: str) -> bytes | None:
        return self._payload

    async def copy_object(
        self,
        src_bucket: str,
        src_key: str,
        dst_bucket: str,
        dst_key: str,
    ) -> None:
        self.copied.append((src_bucket, src_key, dst_bucket, dst_key))

    async def delete_object(self, bucket: str, key: str) -> None:
        self.deleted.append((bucket, key))


def _no_dedupe() -> Any:
    service = MagicMock()
    service.find_best_match = AsyncMock(return_value=None)
    return service


@pytest.mark.asyncio
async def test_publish_happy_path_returns_event_url() -> None:
    draft_id = uuid4()
    user_email = "user@example.com"
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": user_email,
            "event_data": _draft_data(),
        },
        media_rows=[_media_row()],
    )
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        dedupe_service=_no_dedupe(),
    )

    result = await service.publish(draft_id=draft_id, user_email=user_email)

    assert result.poster_id
    assert "/events/" in result.event_url
    assert result.event_url.endswith("/")


@pytest.mark.asyncio
async def test_publish_raises_when_draft_missing() -> None:
    conn = _FakeConnection(draft_row=None, media_rows=[])
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        dedupe_service=_no_dedupe(),
    )
    with pytest.raises(DraftNotFoundError):
        await service.publish(draft_id=uuid4(), user_email="user@example.com")


@pytest.mark.asyncio
async def test_publish_raises_invalid_event_data_on_schema_failure() -> None:
    bad_payload = {"title": "", "venue_name": "Melkweg"}  # title required
    draft_id = uuid4()
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": bad_payload,
        },
        media_rows=[_media_row()],
    )
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        dedupe_service=_no_dedupe(),
    )
    with pytest.raises(InvalidEventDataError):
        await service.publish(draft_id=draft_id, user_email="user@example.com")


@pytest.mark.asyncio
async def test_publish_raises_when_dedupe_finds_match() -> None:
    draft_id = uuid4()
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": _draft_data(),
        },
        media_rows=[_media_row()],
    )
    dedupe = MagicMock()
    duplicate = MagicMock()
    duplicate.poster_id = "existing-poster"
    duplicate.similarity = 0.95
    dedupe.find_best_match = AsyncMock(return_value=duplicate)
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        dedupe_service=dedupe,
    )
    with pytest.raises(DuplicateEventError) as exc_info:
        await service.publish(draft_id=draft_id, user_email="user@example.com")
    assert exc_info.value.details["poster_id"] == "existing-poster"


@pytest.mark.asyncio
async def test_publish_handles_event_data_as_json_string() -> None:
    """The poster_drafts.event_data column is JSONB; asyncpg may surface it as a string."""
    draft_id = uuid4()
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": json.dumps(_draft_data()),
        },
        media_rows=[_media_row()],
    )
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        dedupe_service=_no_dedupe(),
    )
    result = await service.publish(draft_id=draft_id, user_email="user@example.com")
    assert result.poster_id


@pytest.mark.asyncio
async def test_publish_inserts_entity_links_as_typed_array() -> None:
    """Entities should be inserted with a single `links` JSONB column (typed array)."""
    draft_id = uuid4()
    payload = _draft_data()
    payload["entities"] = [
        {
            "name": "DJ Nobu",
            "entity_type": "artist",
            "description": "Headliner",
            "event_role": "headliner",
            "links": [
                {"type": "instagram", "url": "https://instagram.com/dj_nobu"},
                {"type": "spotify", "url": "https://open.spotify.com/artist/abc"},
                {"type": "press_kit", "url": "https://example.com/press.pdf"},
            ],
        }
    ]
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": payload,
        },
        media_rows=[_media_row()],
    )
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        dedupe_service=_no_dedupe(),
    )

    await service.publish(draft_id=draft_id, user_email="user@example.com")

    entity_stmts = [
        (sql, args) for sql, args in conn.executemany_sql if "INSERT INTO entities" in sql
    ]
    assert len(entity_stmts) == 1, "Expected exactly one entity executemany"
    sql, rows = entity_stmts[0]
    normalized = " ".join(sql.split())
    assert "social_media" not in normalized
    assert "urls" not in normalized.replace("embed_urls", "")
    assert "links" in normalized

    assert len(rows) == 1
    row_tuple = rows[0]
    links_payload_json = row_tuple[5]
    assert isinstance(links_payload_json, str)
    parsed = json.loads(links_payload_json)
    assert parsed == [
        {"type": "instagram", "url": "https://instagram.com/dj_nobu"},
        {"type": "spotify", "url": "https://open.spotify.com/artist/abc"},
        {"type": "press_kit", "url": "https://example.com/press.pdf"},
    ]


@pytest.mark.asyncio
async def test_publish_inserts_entity_with_empty_links() -> None:
    """An entity with no links should still insert successfully with an empty array."""
    draft_id = uuid4()
    payload = _draft_data()
    payload["entities"] = [
        {
            "name": "Venue X",
            "entity_type": "venue",
        }
    ]
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": payload,
        },
        media_rows=[_media_row()],
    )
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        dedupe_service=_no_dedupe(),
    )

    await service.publish(draft_id=draft_id, user_email="user@example.com")

    entity_stmts = [
        (sql, args) for sql, args in conn.executemany_sql if "INSERT INTO entities" in sql
    ]
    assert len(entity_stmts) == 1
    _, rows = entity_stmts[0]
    links_payload_json = rows[0][5]
    assert json.loads(links_payload_json) == []


@pytest.mark.asyncio
async def test_publish_rejects_entity_with_legacy_social_media_field() -> None:
    """Schema is extra='forbid' — legacy social_media/urls fields must be rejected."""
    draft_id = uuid4()
    payload = _draft_data()
    payload["entities"] = [
        {
            "name": "DJ Nobu",
            "entity_type": "artist",
            "social_media": {"instagram": "https://instagram.com/dj_nobu"},
        }
    ]
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": payload,
        },
        media_rows=[_media_row()],
    )
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        dedupe_service=_no_dedupe(),
    )
    with pytest.raises(InvalidEventDataError):
        await service.publish(draft_id=draft_id, user_email="user@example.com")


@pytest.mark.asyncio
async def test_insert_event_sql_does_not_include_location_column() -> None:
    """After dropping events.location, the INSERT must not reference it."""
    draft_id = uuid4()
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": _draft_data(),
        },
        media_rows=[_media_row()],
    )
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        dedupe_service=_no_dedupe(),
    )

    await service.publish(draft_id=draft_id, user_email="user@example.com")

    # Find the INSERT INTO events statement
    insert_stmts = [
        (sql, args) for sql, args in conn.executed_sql if "INSERT INTO events" in sql
    ]
    assert len(insert_stmts) == 1, "Expected exactly one INSERT INTO events"
    insert_sql = insert_stmts[0][0]
    insert_args = insert_stmts[0][1]

    # location column must not appear
    # Normalize whitespace to make assertion reliable
    normalized = " ".join(insert_sql.split())
    assert "location," not in normalized, "INSERT still references dropped location column"

    # venue_name must NOT be in the args (it was the value for the removed location column)
    assert "Melkweg" not in insert_args, (
        "venue_name still passed as location param value"
    )


@pytest.mark.asyncio
async def test_upsert_poster_preserves_uploaded_by_on_conflict() -> None:
    """On text_hash conflict, the ON CONFLICT clause must not overwrite
    ``uploaded_by``. Otherwise a second user publishing an identical image
    would transfer ownership of the existing poster (and its edit/delete
    authorization) to themselves.
    """
    draft_id = uuid4()
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "second@example.com",
            "event_data": _draft_data(),
        },
        media_rows=[_media_row()],
    )
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        dedupe_service=_no_dedupe(),
    )

    await service.publish(draft_id=draft_id, user_email="second@example.com")

    upsert_stmts = [
        entry["sql"] for entry in conn.call_log if "INSERT INTO posters" in entry["sql"]
    ]
    assert len(upsert_stmts) == 1, "Expected exactly one INSERT INTO posters"
    normalized = " ".join(upsert_stmts[0].split())
    # Find the ON CONFLICT clause and assert uploaded_by is not in it.
    conflict_idx = normalized.find("ON CONFLICT")
    assert conflict_idx != -1
    conflict_clause = normalized[conflict_idx:]
    assert "uploaded_by" not in conflict_clause, (
        "ON CONFLICT clause still updates uploaded_by — would transfer "
        "poster ownership on text_hash collision"
    )


@pytest.mark.asyncio
async def test_publish_locks_draft_inside_write_transaction() -> None:
    """The ``SELECT ... FOR UPDATE`` on poster_drafts must run inside the
    write transaction so the lock is held through every subsequent write.
    Otherwise a concurrent publish of the same draft can race and duplicate
    the event + poster_media rows.
    """
    draft_id = uuid4()
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": _draft_data(),
        },
        media_rows=[_media_row()],
    )
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        dedupe_service=_no_dedupe(),
    )

    await service.publish(draft_id=draft_id, user_email="user@example.com")

    # The write tx must contain both a FOR UPDATE lock on poster_drafts and
    # the INSERT INTO posters, in that order.
    in_tx = [entry for entry in conn.call_log if entry["in_tx"]]
    lock_idx = next(
        (i for i, e in enumerate(in_tx)
         if "FROM poster_drafts" in e["sql"] and "FOR UPDATE" in e["sql"]),
        None,
    )
    insert_idx = next(
        (i for i, e in enumerate(in_tx) if "INSERT INTO posters" in e["sql"]),
        None,
    )
    assert lock_idx is not None, "No SELECT FOR UPDATE on poster_drafts inside write tx"
    assert insert_idx is not None, "No INSERT INTO posters inside write tx"
    assert lock_idx < insert_idx, (
        "Draft lock acquired after poster insert — does not serialize concurrent publishes"
    )


@pytest.mark.asyncio
async def test_publish_runs_dedupe_inside_write_transaction() -> None:
    """Dedupe must run on the write-transaction connection so any concurrent
    publish that committed before us is visible. Running dedupe before the
    transaction widens the TOCTOU window for duplicate inserts.
    """
    draft_id = uuid4()
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": _draft_data(),
        },
        media_rows=[_media_row()],
    )

    dedupe = MagicMock()
    calls: list[dict[str, Any]] = []

    async def _find(metadata: Any, *, conn: Any = None) -> None:  # type: ignore[override]
        calls.append({"has_conn": conn is not None, "in_tx": getattr(conn, "tx_depth", 0) > 0})
        return None

    dedupe.find_best_match = _find

    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        dedupe_service=dedupe,
    )

    await service.publish(draft_id=draft_id, user_email="user@example.com")

    assert len(calls) == 1
    assert calls[0]["has_conn"] is True, "Dedupe was not passed the write-tx connection"
    assert calls[0]["in_tx"] is True, "Dedupe connection was not inside an active transaction"


@pytest.mark.asyncio
async def test_publish_promotes_draft_media_to_posters_bucket(monkeypatch) -> None:
    """Regression: draft bytes live in the private drafts bucket, but the public
    event page serves media via the posters-bucket CDN. Publish must copy each
    original and preview object into the posters bucket and best-effort delete
    the drafts-bucket originals — otherwise poster_media URLs 404 in prod.
    """
    from local_pulse.shared.settings import settings

    monkeypatch.setattr(settings, "drafts_bucket_name", "drafts", raising=False)
    monkeypatch.setattr(settings, "r2_bucket_name", "localpulse-posters", raising=False)

    draft_id = uuid4()
    media = _media_row()
    media["preview_path"] = "users/abc/poster_preview.webp"
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": _draft_data(),
        },
        media_rows=[media],
    )
    storage = _FakeStorage()
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=storage,
        dedupe_service=_no_dedupe(),
    )

    await service.publish(draft_id=draft_id, user_email="user@example.com")

    src_bucket = "drafts"
    dst_bucket = "localpulse-posters"
    # Copies go drafts -> posters, same bare key, for both original and preview.
    copied_keys = {(src, key, dst) for (src, key, dst, _dst_key) in storage.copied}
    assert (src_bucket, media["storage_path"], dst_bucket) in copied_keys
    assert (src_bucket, media["preview_path"], dst_bucket) in copied_keys
    # Destination key == source key (bare), so build_poster_url can prefix the CDN.
    for _src, key, _dst, dst_key in storage.copied:
        assert key == dst_key, "Destination key drifted from the draft key"

    # Drafts-bucket originals are cleaned up best-effort after commit.
    deleted = {(bucket, key) for (bucket, key) in storage.deleted}
    assert (src_bucket, media["storage_path"]) in deleted
    assert (src_bucket, media["preview_path"]) in deleted


@pytest.mark.asyncio
async def test_publish_cleans_up_promoted_media_on_transaction_rollback(
    monkeypatch,
) -> None:
    """Regression: ``_promote_draft_media_objects`` runs inside the publish
    transaction but its side effects (R2 copies) do not roll back when the
    transaction rolls back. If a later statement in ``publish()`` raises —
    for example ``_insert_event`` — the posters-bucket copies would leak
    unless ``publish()`` explicitly deletes them. Locks in the rollback
    cleanup so a failure after promotion does not leave orphan objects
    with no ``poster_media`` row pointing at them.
    """
    from local_pulse.shared.settings import settings

    monkeypatch.setattr(settings, "drafts_bucket_name", "drafts", raising=False)
    monkeypatch.setattr(settings, "r2_bucket_name", "localpulse-posters", raising=False)

    draft_id = uuid4()
    media = _media_row()
    media["preview_path"] = "users/abc/poster_preview.webp"

    # Force ``_insert_event`` to fail so the transaction rolls back after
    # the media copies have already succeeded.
    class _FailOnInsertEventConnection(_FakeConnection):
        async def execute(self, sql: str, *args: Any) -> str:  # type: ignore[override]
            if "INSERT INTO events" in sql:
                raise RuntimeError("simulated event insert failure")
            return await super().execute(sql, *args)

    conn = _FailOnInsertEventConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": _draft_data(),
        },
        media_rows=[media],
    )
    storage = _FakeStorage()
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=storage,
        dedupe_service=_no_dedupe(),
    )

    with pytest.raises(RuntimeError, match="simulated event insert failure"):
        await service.publish(draft_id=draft_id, user_email="user@example.com")

    # Both copies succeeded before the event insert blew up. Both must now be
    # deleted from the posters bucket so the rolled-back publish leaves no
    # orphan objects behind.
    deleted = {(bucket, key) for (bucket, key) in storage.deleted}
    assert ("localpulse-posters", media["storage_path"]) in deleted
    assert ("localpulse-posters", media["preview_path"]) in deleted


@pytest.mark.asyncio
async def test_publish_does_not_delete_draft_originals_when_copy_unsupported(
    monkeypatch,
) -> None:
    """Regression: in environments where the storage backend exposes
    ``delete_object`` but not ``copy_object`` (local/test fixtures can
    drift into this shape), promotion short-circuits as a no-op. The
    post-commit cleanup must short-circuit too, otherwise publish writes
    ``poster_media`` rows that point at keys we just deleted from the
    only bucket holding them — yielding broken media URLs.
    """
    from local_pulse.shared.settings import settings

    monkeypatch.setattr(settings, "drafts_bucket_name", "drafts", raising=False)
    monkeypatch.setattr(settings, "r2_bucket_name", "localpulse-posters", raising=False)

    class _DeleteOnlyStorage:
        """Supports download + delete, deliberately NOT copy."""

        def __init__(self) -> None:
            self.copied: list[tuple[str, str, str, str]] = []
            self.deleted: list[tuple[str, str]] = []

        async def download_object(self, _bucket: str, _path: str) -> bytes | None:
            return b"poster image bytes"

        async def delete_object(self, bucket: str, key: str) -> None:
            self.deleted.append((bucket, key))

    draft_id = uuid4()
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": _draft_data(),
        },
        media_rows=[_media_row()],
    )
    storage = _DeleteOnlyStorage()
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=storage,
        dedupe_service=_no_dedupe(),
    )

    await service.publish(draft_id=draft_id, user_email="user@example.com")

    assert storage.deleted == [], (
        "Cleanup deleted drafts-bucket originals in an environment without "
        "copy_object — the only copy of the media was just removed."
    )


@pytest.mark.asyncio
async def test_publish_does_not_delete_draft_originals_when_dst_bucket_missing(
    monkeypatch,
) -> None:
    """Regression: if ``r2_bucket_name`` (destination) is unset but
    ``drafts_bucket_name`` is set, promotion is a no-op and the cleanup step
    must also be a no-op. Previously the cleanup guard only checked
    ``not src_bucket`` and ``src_bucket == dst_bucket``, so the drafts-bucket
    originals were deleted even though nothing was promoted — leaving
    ``poster_media`` rows pointing at keys that no longer existed.
    """
    from local_pulse.shared.settings import settings

    monkeypatch.setattr(settings, "drafts_bucket_name", "drafts", raising=False)
    monkeypatch.setattr(settings, "r2_bucket_name", None, raising=False)

    draft_id = uuid4()
    media = _media_row()
    media["preview_path"] = "users/abc/poster_preview.webp"
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": _draft_data(),
        },
        media_rows=[media],
    )
    storage = _FakeStorage()
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=storage,
        dedupe_service=_no_dedupe(),
    )

    await service.publish(draft_id=draft_id, user_email="user@example.com")

    assert storage.copied == [], "Copy ran despite missing destination bucket"
    assert storage.deleted == [], (
        "Cleanup deleted drafts-bucket objects that were never promoted"
    )


@pytest.mark.asyncio
async def test_publish_cleans_up_partial_copies_on_promotion_failure(
    monkeypatch,
) -> None:
    """Regression: when ``asyncio.gather`` over ``copy_object`` raises after
    one copy already succeeded, the successfully-copied object must be
    deleted from the destination bucket. Otherwise the rolled-back publish
    leaves an orphan in the posters bucket that no ``poster_media`` row
    points at (and no future cleanup touches).
    """
    from local_pulse.shared.settings import settings

    monkeypatch.setattr(settings, "drafts_bucket_name", "drafts", raising=False)
    monkeypatch.setattr(settings, "r2_bucket_name", "localpulse-posters", raising=False)

    draft_id = uuid4()
    media = _media_row()
    media["preview_path"] = "users/abc/poster_preview.webp"
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": _draft_data(),
        },
        media_rows=[media],
    )

    class _FailingStorage(_FakeStorage):
        async def copy_object(
            self,
            src_bucket: str,
            src_key: str,
            dst_bucket: str,
            dst_key: str,
        ) -> None:
            if src_key == media["preview_path"]:
                raise RuntimeError("simulated R2 failure on preview copy")
            await super().copy_object(src_bucket, src_key, dst_bucket, dst_key)

    storage = _FailingStorage()
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=storage,
        dedupe_service=_no_dedupe(),
    )

    with pytest.raises(RuntimeError, match="simulated R2 failure"):
        await service.publish(draft_id=draft_id, user_email="user@example.com")

    # The successful copy of the primary original must be cleaned up from the
    # destination bucket so a rolled-back publish leaves no orphans.
    deleted = {(bucket, key) for (bucket, key) in storage.deleted}
    assert ("localpulse-posters", media["storage_path"]) in deleted, (
        "Partially-copied object in posters bucket was not cleaned up after failure"
    )


@pytest.mark.asyncio
async def test_publish_reads_draft_payload_under_the_lock() -> None:
    """The draft row + media rows + event_data must be read *inside* the
    write transaction (after the FOR UPDATE lock). Reading the payload
    outside the lock lets a concurrent draft edit race with publish and
    produce a published event that reflects stale data (the patched copy
    gets deleted by the DELETE-draft step).
    """
    draft_id = uuid4()
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": _draft_data(),
        },
        media_rows=[_media_row()],
    )
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        dedupe_service=_no_dedupe(),
    )

    await service.publish(draft_id=draft_id, user_email="user@example.com")

    # Every read against poster_drafts or poster_draft_media must occur
    # inside the transaction — no pre-flight "read before lock" is allowed.
    out_of_tx_reads = [
        entry
        for entry in conn.call_log
        if not entry["in_tx"]
        and entry["kind"] in {"fetchrow", "fetch"}
        and (
            "FROM poster_drafts" in entry["sql"]
            or "FROM poster_draft_media" in entry["sql"]
        )
    ]
    assert out_of_tx_reads == [], (
        "Draft payload was read outside the write transaction, "
        "so a concurrent PATCH can race the publish:\n"
        + "\n".join(e["sql"].strip().split("\n")[0] for e in out_of_tx_reads)
    )
