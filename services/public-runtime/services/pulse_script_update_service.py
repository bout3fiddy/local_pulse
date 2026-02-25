"""Planning helpers for Pulse Script persistence updates."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class PulseScriptUpdatePlan:
    query: str
    params: tuple[Any, ...]
    updates_search_blob: bool


def build_pulse_script_update_plan(
    *,
    sanitized_script: str,
    poster_id: str,
    user_email: str,
    search_blob: dict[str, Any] | None,
) -> PulseScriptUpdatePlan:
    has_valid_search_blob = bool(search_blob and search_blob.get("title"))
    if has_valid_search_blob:
        return PulseScriptUpdatePlan(
            query="""
            UPDATE posters
            SET compiled_pulse_script = $1,
                search_blob = $2::jsonb,
                published = TRUE,
                last_edited_by = $3,
                last_edited_at = NOW(),
                updated_at = NOW()
            WHERE poster_id = $4
            """,
            params=(sanitized_script, json.dumps(search_blob), user_email, poster_id),
            updates_search_blob=True,
        )

    return PulseScriptUpdatePlan(
        query="""
        UPDATE posters
        SET compiled_pulse_script = $1,
            published = TRUE,
            last_edited_by = $2,
            last_edited_at = NOW(),
            updated_at = NOW()
        WHERE poster_id = $3
        """,
        params=(sanitized_script, user_email, poster_id),
        updates_search_blob=False,
    )
