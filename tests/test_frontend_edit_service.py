"""Tests for edit service update orchestration."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from apps.frontend.repositories.base import NOT_PROVIDED
from apps.frontend.services import edit_service


@pytest.mark.asyncio
async def test_apply_update_request_updates_event_fields() -> None:
    payload = SimpleNamespace(
        event_id=None,
        title="New Title",
        description=None,
        event_datetime=None,
        door_time=None,
        pricing=None,
        is_cancelled=None,
        is_sold_out=None,
        is_postponed=None,
        location=None,
        event_page_url=None,
        ticketing_url=None,
        venue_name=None,
        venue_address=None,
        venue_place_id=None,
        performers_add=None,
        performers_remove=None,
        event_type=None,
        genres=None,
        art_styles=None,
    )

    with patch.object(edit_service.EventRepository, "update_event", new=AsyncMock()) as mock_update:
        await edit_service.apply_update_request(
            conn=AsyncMock(),
            poster_id="poster-1",
            user_email="user@example.com",
            payload=payload,
            event_datetime_val=NOT_PROVIDED,
            door_time_val=NOT_PROVIDED,
        )

    assert mock_update.await_args is not None
    kwargs = mock_update.await_args.kwargs
    assert kwargs["title"] == "New Title"
    assert kwargs["description"] is NOT_PROVIDED


@pytest.mark.asyncio
async def test_apply_update_request_updates_venue_and_location() -> None:
    payload = SimpleNamespace(
        event_id="1",
        title=None,
        description=None,
        event_datetime=None,
        door_time=None,
        pricing=None,
        is_cancelled=None,
        is_sold_out=None,
        is_postponed=None,
        location=None,
        event_page_url=None,
        ticketing_url=None,
        venue_name="Venue",
        venue_address="Address",
        venue_place_id=None,
        performers_add=None,
        performers_remove=None,
        event_type=None,
        genres=None,
        art_styles=None,
    )

    with (
        patch.object(edit_service.EventRepository, "update_event", new=AsyncMock()),
        patch.object(edit_service, "lookup_and_update_venue", new=AsyncMock(return_value={"address": "Address"})) as mock_lookup,
        patch.object(edit_service, "_update_event_location", new=AsyncMock()) as mock_location,
    ):
        await edit_service.apply_update_request(
            conn=AsyncMock(),
            poster_id="poster-1",
            user_email="user@example.com",
            payload=payload,
            event_datetime_val=NOT_PROVIDED,
            door_time_val=NOT_PROVIDED,
        )

    assert mock_lookup.await_args is not None
    assert mock_location.await_args is not None


@pytest.mark.asyncio
async def test_apply_update_request_performer_add_remove() -> None:
    payload = SimpleNamespace(
        event_id=None,
        title=None,
        description=None,
        event_datetime=None,
        door_time=None,
        pricing=None,
        is_cancelled=None,
        is_sold_out=None,
        is_postponed=None,
        location=None,
        event_page_url=None,
        ticketing_url=None,
        venue_name=None,
        venue_address=None,
        venue_place_id=None,
        performers_add=[{"name": "Artist"}],
        performers_remove=["Old Artist"],
        event_type=None,
        genres=None,
        art_styles=None,
    )

    with (
        patch.object(edit_service.EventRepository, "update_event", new=AsyncMock()),
        patch.object(edit_service, "_process_performers_add", new=AsyncMock(return_value=["Artist"])) as mock_add,
        patch.object(edit_service.EventRepository, "update_performers_array", new=AsyncMock()) as mock_update_array,
        patch.object(edit_service.PerformerRepository, "delete_performers", new=AsyncMock()) as mock_delete,
    ):
        await edit_service.apply_update_request(
            conn=AsyncMock(),
            poster_id="poster-1",
            user_email="user@example.com",
            payload=payload,
            event_datetime_val=NOT_PROVIDED,
            door_time_val=NOT_PROVIDED,
        )

    assert mock_add.await_args is not None
    assert mock_delete.await_args is not None
    assert mock_update_array.await_args_list
