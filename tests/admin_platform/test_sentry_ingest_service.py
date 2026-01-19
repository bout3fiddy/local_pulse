"""Tests for Sentry ingestion service."""

from __future__ import annotations

import datetime as dt
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from apps.admin_platform.analytics_platform.services.sentry_ingest_service import SentryIngestService
from apps.shared.settings import settings


@pytest.mark.asyncio
async def test_sentry_ingest_fetches_stats_and_issues(monkeypatch: pytest.MonkeyPatch) -> None:
    day = dt.date(2026, 1, 18)
    monkeypatch.setattr(settings, "sentry_org_slug", "acme")
    monkeypatch.setattr(settings, "sentry_project_slug", "admin")
    monkeypatch.setattr(settings, "sentry_api_token", "token")
    monkeypatch.setattr(settings, "sentry_api_base_url", "https://sentry.example/api/0")
    monkeypatch.setattr(settings, "analytics_sentry_top_issues_limit", 5)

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
            payload = [
                {
                    "id": "123",
                    "title": "Null pointer",
                    "count": "7",
                    "status": "unresolved",
                    "firstSeen": "2026-01-18T01:00:00Z",
                    "lastSeen": "2026-01-18T12:00:00Z",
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
    assert result.project_rows == 1
    assert result.issue_rows == 1
