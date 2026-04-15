"""Unit tests for the entity CRUD routes and Pydantic link validation.

Covers the migration from dual `social_media` / `urls` fields to a single
`links: list[{type, url}]` column. Structural validation is enforced by the
shared `EntityLink` Pydantic model — legacy fields fail with
`extra='forbid'`, malformed entries fail with `ValidationError`.
"""

import json
import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.public_runtime.api.edit_routes import (
    AddEntityRequest,
    PatchEntityRequest,
    add_entity,
    patch_entity_route,
)

USER_EMAIL = "user@example.com"
POSTER_ID = "00000000-0000-0000-0000-000000000001"


# ---------------------------------------------------------------------------
# AddEntityRequest / PatchEntityRequest — links replaces social_media + urls
# ---------------------------------------------------------------------------


def test_add_entity_request_accepts_links_field() -> None:
    req = AddEntityRequest(
        name="DJ Nobu",
        entity_type="artist",
        links=[{"type": "instagram", "url": "https://instagram.com/dj_nobu"}],
    )
    assert req.links is not None
    assert len(req.links) == 1
    assert req.links[0].type == "instagram"
    assert req.links[0].url == "https://instagram.com/dj_nobu"


def test_add_entity_request_trims_link_whitespace() -> None:
    req = AddEntityRequest(
        name="DJ Nobu",
        entity_type="artist",
        links=[{"type": "  instagram  ", "url": "  https://example.com  "}],
    )
    assert req.links is not None
    assert req.links[0].type == "instagram"
    assert req.links[0].url == "https://example.com"


def test_add_entity_request_rejects_empty_link_type() -> None:
    with pytest.raises(ValidationError):
        AddEntityRequest(
            name="DJ Nobu",
            entity_type="artist",
            links=[{"type": "", "url": "https://example.com"}],
        )


def test_add_entity_request_rejects_empty_link_url() -> None:
    with pytest.raises(ValidationError):
        AddEntityRequest(
            name="DJ Nobu",
            entity_type="artist",
            links=[{"type": "instagram", "url": "   "}],
        )


def test_add_entity_request_rejects_non_list_links() -> None:
    with pytest.raises(ValidationError):
        AddEntityRequest.model_validate(
            {
                "name": "DJ Nobu",
                "entity_type": "artist",
                "links": {"type": "instagram", "url": "https://example.com"},
            }
        )


def test_add_entity_request_rejects_legacy_social_media_field() -> None:
    with pytest.raises(ValidationError):
        AddEntityRequest.model_validate(
            {
                "name": "DJ Nobu",
                "entity_type": "artist",
                "social_media": {"instagram": "https://instagram.com/dj_nobu"},
            }
        )


def test_add_entity_request_rejects_legacy_urls_field() -> None:
    with pytest.raises(ValidationError):
        AddEntityRequest.model_validate(
            {
                "name": "DJ Nobu",
                "entity_type": "artist",
                "urls": [{"type": "instagram", "url": "https://example.com"}],
            }
        )


def test_patch_entity_request_accepts_links_partial() -> None:
    patch = PatchEntityRequest(
        links=[{"type": "website", "url": "https://example.com"}]
    )
    dumped = patch.model_dump(exclude_unset=True)
    assert dumped == {
        "links": [{"type": "website", "url": "https://example.com"}]
    }


def test_patch_entity_request_rejects_legacy_social_media_field() -> None:
    with pytest.raises(ValidationError):
        PatchEntityRequest.model_validate(
            {"social_media": {"instagram": "https://instagram.com/dj_nobu"}}
        )


# ---------------------------------------------------------------------------
# add_entity route — serializes links to JSONB
# ---------------------------------------------------------------------------


def _mock_db_pool(*, fetchval_return: object = 1) -> MagicMock:
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value=fetchval_return)
    conn.execute = AsyncMock(return_value=None)
    conn.fetch = AsyncMock(return_value=[])
    tx_ctx = AsyncMock()
    tx_ctx.__aenter__.return_value = None
    tx_ctx.__aexit__.return_value = None
    conn.transaction.return_value = tx_ctx
    pool = MagicMock()
    acquire_ctx = AsyncMock()
    acquire_ctx.__aenter__.return_value = conn
    acquire_ctx.__aexit__.return_value = None
    pool.acquire.return_value = acquire_ctx
    return pool, conn


@pytest.mark.asyncio
async def test_add_entity_route_inserts_links_as_jsonb() -> None:
    pool, conn = _mock_db_pool(fetchval_return=42)

    with patch("local_pulse.public_runtime.api.edit_routes.db") as db_mock:
        db_mock.pool = pool
        with patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            AsyncMock(return_value=None),
        ), patch(
            "local_pulse.public_runtime.api.edit_routes._rebuild_entity_search_fields",
            AsyncMock(return_value=None),
        ):
            request = AddEntityRequest(
                name="DJ Nobu",
                entity_type="artist",
                description=None,
                event_role="headliner",
                links=[
                    {"type": "instagram", "url": "https://instagram.com/dj_nobu"},
                    {"type": "press_kit", "url": "https://example.com/press.pdf"},
                ],
            )
            await add_entity(POSTER_ID, request, user_email=USER_EMAIL)

    fetchval_calls = conn.fetchval.await_args_list
    insert_call = next(
        (c for c in fetchval_calls if "INSERT INTO entities" in c.args[0]),
        None,
    )
    assert insert_call is not None, "Expected INSERT INTO entities call"
    sql = " ".join(insert_call.args[0].split())
    assert "links" in sql
    assert "social_media" not in sql
    assert " urls" not in sql

    link_arg_idx = 5  # matches VALUES ($1 poster, $2 name, $3 type, $4 desc, $5 role, $6 links, $7 sort_order)
    links_json = insert_call.args[1 + link_arg_idx]
    assert json.loads(links_json) == [
        {"type": "instagram", "url": "https://instagram.com/dj_nobu"},
        {"type": "press_kit", "url": "https://example.com/press.pdf"},
    ]


# ---------------------------------------------------------------------------
# patch_entity_route — links patch replaces the whole array
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_patch_entity_replaces_links_whole_array() -> None:
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value=POSTER_ID)
    conn.execute = AsyncMock(return_value=None)
    conn.fetch = AsyncMock(return_value=[])
    tx_ctx = AsyncMock()
    tx_ctx.__aenter__.return_value = None
    tx_ctx.__aexit__.return_value = None
    conn.transaction.return_value = tx_ctx
    pool = MagicMock()
    acquire_ctx = AsyncMock()
    acquire_ctx.__aenter__.return_value = conn
    acquire_ctx.__aexit__.return_value = None
    pool.acquire.return_value = acquire_ctx

    with patch("local_pulse.public_runtime.api.edit_routes.db") as db_mock:
        db_mock.pool = pool
        with patch(
            "local_pulse.public_runtime.api.edit_routes.require_poster_owner",
            AsyncMock(return_value=None),
        ), patch(
            "local_pulse.public_runtime.api.edit_routes._rebuild_entity_search_fields",
            AsyncMock(return_value=None),
        ):
            patch_request = PatchEntityRequest(
                links=[{"type": "website", "url": "https://example.com"}]
            )
            await patch_entity_route(
                POSTER_ID, 99, patch_request, user_email=USER_EMAIL
            )

    update_calls = [c for c in conn.execute.await_args_list if "UPDATE entities" in c.args[0]]
    assert len(update_calls) == 1
    sql = " ".join(update_calls[0].args[0].split())
    assert "links = $1::jsonb" in sql
    links_json = update_calls[0].args[1]
    assert json.loads(links_json) == [
        {"type": "website", "url": "https://example.com"}
    ]


# ---------------------------------------------------------------------------
# EntityDraft (ingestion) — legacy fields must fail schema validation
# ---------------------------------------------------------------------------


def test_entity_draft_accepts_links_field() -> None:
    from local_pulse.ingestion.core.event_draft_data import EntityDraft

    draft = EntityDraft(
        name="DJ Nobu",
        entity_type="artist",
        links=[
            {"type": "instagram", "url": "https://instagram.com/dj_nobu"},
            {"type": "spotify", "url": "https://open.spotify.com/artist/abc"},
        ],
    )
    assert len(draft.links) == 2
    assert draft.links[0].type == "instagram"
    assert draft.links[0].url == "https://instagram.com/dj_nobu"


def test_entity_draft_rejects_legacy_social_media_field() -> None:
    from local_pulse.ingestion.core.event_draft_data import EntityDraft

    with pytest.raises(ValidationError):
        EntityDraft.model_validate(
            {
                "name": "DJ Nobu",
                "entity_type": "artist",
                "social_media": {"instagram": "https://instagram.com/dj_nobu"},
            }
        )


def test_entity_draft_rejects_legacy_urls_field() -> None:
    from local_pulse.ingestion.core.event_draft_data import EntityDraft

    with pytest.raises(ValidationError):
        EntityDraft.model_validate(
            {
                "name": "DJ Nobu",
                "entity_type": "artist",
                "urls": [{"type": "instagram", "url": "https://instagram.com/dj_nobu"}],
            }
        )


def test_entity_draft_rejects_link_with_empty_type() -> None:
    from local_pulse.ingestion.core.event_draft_data import EntityDraft

    with pytest.raises(ValidationError):
        EntityDraft.model_validate(
            {
                "name": "DJ Nobu",
                "entity_type": "artist",
                "links": [{"type": "", "url": "https://example.com"}],
            }
        )


def test_entity_draft_enforces_max_links() -> None:
    from local_pulse.ingestion.core.event_draft_data import EntityDraft, MAX_ENTITY_LINKS

    too_many = [
        {"type": f"type{i}", "url": f"https://example.com/{i}"}
        for i in range(MAX_ENTITY_LINKS + 1)
    ]
    with pytest.raises(ValidationError):
        EntityDraft.model_validate(
            {"name": "DJ Nobu", "entity_type": "artist", "links": too_many}
        )
