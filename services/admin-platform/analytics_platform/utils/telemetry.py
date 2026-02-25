"""Telemetry constants shared across analytics services."""

from __future__ import annotations

ENGAGED_EVENTS: tuple[str, ...] = (
    "search_submitted",
    "event_viewed",
    "event_liked",
)

USER_ACTIVITY_EVENTS: tuple[str, ...] = (
    "search_submitted",
    "event_viewed",
    "event_liked",
    "search_result_clicked",
    "filter_applied",
    "event_dwell",
    "share_clicked",
    "copy_link",
    "upload_started",
    "upload_completed",
    "auth_started",
    "auth_completed",
)
