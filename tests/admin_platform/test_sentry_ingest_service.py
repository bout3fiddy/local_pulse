"""Tests for Sentry ingestion service."""

from __future__ import annotations

import datetime as dt
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from local_pulse.admin_platform.analytics_platform.services import sentry_ingest_service
from local_pulse.admin_platform.analytics_platform.services.sentry_ingest_service import (
    SentryIngestService,
    SentryTraceError,
)
from local_pulse.shared.settings import settings


@pytest.mark.asyncio
async def test_sentry_ingest_fetches_stats_and_issues(monkeypatch: pytest.MonkeyPatch) -> None:
    day = dt.date(2026, 1, 18)
    monkeypatch.setattr(settings, "sentry_org_slug", "acme")
    monkeypatch.setattr(settings, "sentry_project_slug", "admin")
    monkeypatch.setattr(settings, "sentry_api_token", "token")
    monkeypatch.setattr(settings, "sentry_api_base_url", "https://sentry.example/api/0")
    monkeypatch.setattr(settings, "analytics_sentry_top_issues_limit", 5)
    start = dt.datetime.combine(day, dt.time.min, tzinfo=dt.timezone.utc).isoformat()
    end = (dt.datetime.combine(day, dt.time.min, tzinfo=dt.timezone.utc) + dt.timedelta(days=1)).isoformat()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/stats/"):
            query = request.url.params.get("query", "")
            if "error" in query:
                payload = [[1, 5], [2, 3]]
            else:
                payload = [[1, 10]]
            return httpx.Response(200, json=payload)
        if request.url.path.endswith("/projects/acme/admin/"):
            return httpx.Response(200, json={"id": "123"})
        if request.url.path.endswith("/issues/"):
            assert request.url.params.get("start") == start
            assert request.url.params.get("end") == end
            assert "statsPeriod" not in request.url.params
            payload = [
                {
                    "id": "123",
                    "title": "Null pointer",
                    "count": "7",
                    "status": "unresolved",
                    "firstSeen": "2026-01-18T01:00:00Z",
                    "lastSeen": "2026-01-18T12:00:00Z",
                    # New fields
                    "permalink": "https://sentry.io/organizations/acme/issues/123/",
                    "shortId": "ADMIN-123",
                    "level": "error",
                    "culprit": "app.api.handlers.process_request",
                    "platform": "python",
                    "userCount": 42,
                    "type": "error",
                }
            ]
            return httpx.Response(200, json=payload)
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        repo = MagicMock()
        repo.upsert_project_stats = AsyncMock(return_value=1)
        repo.replace_top_issues = AsyncMock(return_value=1)

        service = SentryIngestService(repo, http_client=client)
        result = await service.run_daily_ingest(day)

    repo.upsert_project_stats.assert_awaited_once()
    stats_row = repo.upsert_project_stats.call_args.args[0]
    assert stats_row.error_events_count == 8
    assert stats_row.transaction_events_count == 10

    repo.replace_top_issues.assert_awaited_once()
    issues = repo.replace_top_issues.call_args.args[2]
    assert len(issues) == 1
    issue = issues[0]
    assert issue.issue_id == "123"
    assert issue.title == "Null pointer"
    assert issue.count == 7
    assert issue.is_unresolved is True
    # Verify new fields are captured
    assert issue.permalink == "https://sentry.io/organizations/acme/issues/123/"
    assert issue.short_id == "ADMIN-123"
    assert issue.level == "error"
    assert issue.culprit == "app.api.handlers.process_request"
    assert issue.platform == "python"
    assert issue.user_count == 42
    assert issue.type == "error"
    assert result.project_rows == 1
    assert result.issue_rows == 1


@pytest.mark.asyncio
async def test_sentry_ingest_handles_missing_optional_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that ingest handles missing optional fields gracefully."""
    day = dt.date(2026, 1, 18)
    monkeypatch.setattr(settings, "sentry_org_slug", "acme")
    monkeypatch.setattr(settings, "sentry_project_slug", "admin")
    monkeypatch.setattr(settings, "sentry_api_token", "token")
    monkeypatch.setattr(settings, "sentry_api_base_url", "https://sentry.example/api/0")
    monkeypatch.setattr(settings, "analytics_sentry_top_issues_limit", 5)
    start = dt.datetime.combine(day, dt.time.min, tzinfo=dt.timezone.utc).isoformat()
    end = (dt.datetime.combine(day, dt.time.min, tzinfo=dt.timezone.utc) + dt.timedelta(days=1)).isoformat()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/stats/"):
            return httpx.Response(200, json=[[1, 1]])
        if request.url.path.endswith("/projects/acme/admin/"):
            return httpx.Response(200, json={"id": "123"})
        if request.url.path.endswith("/issues/"):
            assert request.url.params.get("start") == start
            assert request.url.params.get("end") == end
            assert "statsPeriod" not in request.url.params
            # Minimal response without optional fields
            payload = [
                {
                    "id": "456",
                    "title": "Connection error",
                    "count": "3",
                    "status": "resolved",
                    "firstSeen": "2026-01-18T00:00:00Z",
                    "lastSeen": "2026-01-18T01:00:00Z",
                    # No optional fields
                }
            ]
            return httpx.Response(200, json=payload)
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        repo = MagicMock()
        repo.upsert_project_stats = AsyncMock(return_value=1)
        repo.replace_top_issues = AsyncMock(return_value=1)

        service = SentryIngestService(repo, http_client=client)
        result = await service.run_daily_ingest(day)

    issues = repo.replace_top_issues.call_args.args[2]
    assert len(issues) == 1
    issue = issues[0]
    assert issue.issue_id == "456"
    assert issue.title == "Connection error"
    assert issue.is_unresolved is False
    # Verify optional fields default to None/0
    assert issue.permalink is None
    assert issue.short_id is None
    assert issue.level is None
    assert issue.culprit is None
    assert issue.platform is None
    assert issue.user_count == 0
    assert issue.type is None
    assert result.issue_rows == 1


@pytest.mark.asyncio
async def test_fetch_issue_latest_event_rejects_invalid_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "sentry_org_slug", "acme")
    monkeypatch.setattr(settings, "sentry_api_token", "token")
    monkeypatch.setattr(settings, "sentry_api_base_url", "https://sentry.example/api/0")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"unexpected": "list"}])

    @asynccontextmanager
    async def mock_async_http_client(
        *,
        timeout: float | httpx.Timeout | None = None,
        follow_redirects: bool = True,
    ) -> AsyncIterator[httpx.AsyncClient]:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            yield client

    monkeypatch.setattr(sentry_ingest_service, "async_http_client", mock_async_http_client)

    with pytest.raises(SentryTraceError, match="Invalid response format"):
        await sentry_ingest_service.fetch_issue_latest_event("issue-123")


@pytest.mark.asyncio
async def test_fetch_issue_latest_event_requires_canonical_event_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "sentry_org_slug", "acme")
    monkeypatch.setattr(settings, "sentry_api_token", "token")
    monkeypatch.setattr(settings, "sentry_api_base_url", "https://sentry.example/api/0")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "legacy-only-id",
                "title": "Legacy payload",
                "entries": [],
                "tags": [],
            },
        )

    @asynccontextmanager
    async def mock_async_http_client(
        *,
        timeout: float | httpx.Timeout | None = None,
        follow_redirects: bool = True,
    ) -> AsyncIterator[httpx.AsyncClient]:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            yield client

    monkeypatch.setattr(sentry_ingest_service, "async_http_client", mock_async_http_client)

    with pytest.raises(SentryTraceError, match="missing eventID"):
        await sentry_ingest_service.fetch_issue_latest_event("issue-legacy")


def test_parse_sentry_issue_normalizes_payload_fields() -> None:
    parsed = sentry_ingest_service._parse_sentry_issue(
        {
            "id": "123",
            "title": "Null pointer",
            "count": "7",
            "status": "unresolved",
            "firstSeen": "2026-01-18T01:00:00Z",
            "lastSeen": "2026-01-18T12:00:00Z",
            "permalink": "https://sentry.io/organizations/acme/issues/123/",
            "shortId": "ADMIN-123",
            "level": "error",
            "culprit": "app.api.handlers.process_request",
            "platform": "python",
            "userCount": "42",
            "type": "error",
        }
    )

    assert parsed is not None
    assert parsed.issue_id == "123"
    assert parsed.title == "Null pointer"
    assert parsed.count == 7
    assert parsed.is_unresolved is True
    assert parsed.user_count == 42
    assert parsed.issue_type == "error"
    assert parsed.permalink == "https://sentry.io/organizations/acme/issues/123/"


def test_parse_sentry_issue_rejects_missing_required_fields() -> None:
    assert sentry_ingest_service._parse_sentry_issue({"id": "123"}) is None
    assert sentry_ingest_service._parse_sentry_issue({"title": "Missing id"}) is None


def test_normalize_stacktrace_frame_handles_mixed_key_styles() -> None:
    frame = {
        "filename": "app/main.py",
        "lineNo": 42,
        "colNo": 7,
        "contextLine": "raise RuntimeError('boom')",
        "preContext": ["def handler():"],
        "postContext": ["return None"],
        "inApp": False,
    }

    normalized = sentry_ingest_service._normalize_stacktrace_frame(frame)

    assert normalized is not None
    assert normalized.filename == "app/main.py"
    assert normalized.lineno == 42
    assert normalized.colno == 7
    assert normalized.context_line == "raise RuntimeError('boom')"
    assert normalized.pre_context == ["def handler():"]
    assert normalized.post_context == ["return None"]
    assert normalized.in_app is False


def test_normalize_stacktrace_frame_keeps_function_only_frame() -> None:
    normalized = sentry_ingest_service._normalize_stacktrace_frame({"function": "handler"})

    assert normalized is not None
    assert normalized.function == "handler"
    assert normalized.filename == ""
