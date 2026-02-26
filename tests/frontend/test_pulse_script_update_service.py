"""Tests for Pulse Script update planning service."""

from __future__ import annotations

import json

from local_pulse.public_runtime.services.pulse_script_update_service import build_pulse_script_update_plan

POSTER_ID = "poster-1"
USER_EMAIL = "user@example.com"
SCRIPT = "## Updated"


def test_build_pulse_script_update_plan_updates_search_blob_when_title_exists() -> None:
    search_blob = {"title": "Event", "venue_city": "Amsterdam"}

    plan = build_pulse_script_update_plan(
        sanitized_script=SCRIPT,
        poster_id=POSTER_ID,
        user_email=USER_EMAIL,
        search_blob=search_blob,
    )

    assert plan.updates_search_blob is True
    assert "search_blob = $2::jsonb" in plan.query
    assert plan.params[0] == SCRIPT
    assert json.loads(plan.params[1]) == search_blob
    assert plan.params[2] == USER_EMAIL
    assert plan.params[3] == POSTER_ID


def test_build_pulse_script_update_plan_preserves_existing_search_blob_when_invalid() -> None:
    plan = build_pulse_script_update_plan(
        sanitized_script=SCRIPT,
        poster_id=POSTER_ID,
        user_email=USER_EMAIL,
        search_blob={},
    )

    assert plan.updates_search_blob is False
    assert "search_blob = $2::jsonb" not in plan.query
    assert plan.params == (SCRIPT, USER_EMAIL, POSTER_ID)
