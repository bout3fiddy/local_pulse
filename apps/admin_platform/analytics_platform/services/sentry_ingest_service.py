"""Sentry ingestion service for reliability rollups."""

from __future__ import annotations

import datetime as dt
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import httpx

from apps.admin_platform.analytics_platform.repositories.sentry_repository import (
    SentryIssueRow,
    SentryProjectStatsRow,
    SentryRepository,
)
from apps.shared.http_client import async_http_client, handle_http_error
from apps.shared.settings import settings

MIN_STATS_ENTRY_LENGTH = 2


@dataclass(frozen=True)
class SentryIngestResult:
    day: dt.date
    project_rows: int
    issue_rows: int


class SentryIngestService:
    """Fetches Sentry stats and stores daily rollups."""

    def __init__(
        self,
        repository: SentryRepository,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._repository = repository
        self._http_client = http_client

    async def run_daily_ingest(self, day: dt.date) -> SentryIngestResult:
        self._ensure_configured()
        project_slug = settings.sentry_project_slug
        top_limit = settings.analytics_sentry_top_issues_limit

        async with self._client() as client:
            error_count = await self._fetch_project_stats(
                client,
                day,
                event_type="error",
            )
            transaction_count = await self._fetch_project_stats(
                client,
                day,
                event_type="transaction",
            )
            stats_row = SentryProjectStatsRow(
                day=day,
                project_slug=project_slug,
                error_events_count=error_count,
                transaction_events_count=transaction_count,
            )
            project_rows = await self._repository.upsert_project_stats(stats_row)

            issues = await self._fetch_top_issues(client, day, limit=top_limit)
            issue_rows = await self._repository.replace_top_issues(day, project_slug, issues)

        return SentryIngestResult(day=day, project_rows=project_rows, issue_rows=issue_rows)

    def _ensure_configured(self) -> None:
        missing: list[str] = []
        for name, value in (
            ("SENTRY_ORG_SLUG", settings.sentry_org_slug),
            ("SENTRY_PROJECT_SLUG", settings.sentry_project_slug),
            ("SENTRY_API_TOKEN", settings.sentry_api_token),
        ):
            if _is_placeholder(value):
                missing.append(name)
        if missing:
            raise RuntimeError("Sentry ingest not configured. Set: " + ", ".join(missing))

    @asynccontextmanager
    async def _client(self) -> AsyncIterator[httpx.AsyncClient]:
        if self._http_client is not None:
            yield self._http_client
            return
        async with async_http_client(timeout=15.0) as client:
            yield client

    async def _fetch_project_stats(
        self,
        client: httpx.AsyncClient,
        day: dt.date,
        *,
        event_type: str,
    ) -> int:
        start = dt.datetime.combine(day, dt.time.min, tzinfo=dt.timezone.utc)
        end = start + dt.timedelta(days=1)
        url = _sentry_url(
            f"/projects/{settings.sentry_org_slug}/{settings.sentry_project_slug}/stats/"
        )
        params = {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "interval": "1d",
            "stat": "received",
            "query": f"event.type:{event_type}",
        }
        payload = await _get_json(client, url, params)
        if not isinstance(payload, list):
            return 0
        return _sum_stats(payload)

    async def _fetch_top_issues(
        self,
        client: httpx.AsyncClient,
        day: dt.date,
        *,
        limit: int,
    ) -> list[SentryIssueRow]:
        project_id = await _fetch_project_id(client)
        if not project_id:
            return []
        url = _sentry_url(f"/organizations/{settings.sentry_org_slug}/issues/")
        params = {
            "project": project_id,
            "statsPeriod": "1d",
            "sort": "freq",
            "limit": str(limit),
            "query": "",
        }
        payload = await _get_json(client, url, params)
        if not isinstance(payload, list):
            return []
        issues: list[SentryIssueRow] = []
        for issue in payload[:limit]:
            issue_id = str(issue.get("id") or "")
            title = str(issue.get("title") or "")
            if not issue_id or not title:
                continue
            count_raw = issue.get("count")
            try:
                count = int(count_raw)
            except (TypeError, ValueError):
                count = 0
            status = str(issue.get("status") or "")
            issues.append(
                SentryIssueRow(
                    day=day,
                    issue_id=issue_id,
                    project_slug=settings.sentry_project_slug,
                    title=title,
                    count=count,
                    first_seen=_parse_datetime(issue.get("firstSeen")),
                    last_seen=_parse_datetime(issue.get("lastSeen")),
                    is_unresolved=status == "unresolved",
                )
            )
        return issues


def _sentry_url(path: str) -> str:
    base = settings.sentry_api_base_url.rstrip("/")
    return f"{base}{path}"


def _auth_headers() -> dict[str, str]:
    token = settings.sentry_api_token or ""
    return {"Authorization": f"Bearer {token}"}


def _is_placeholder(value: str | None) -> bool:
    if not value:
        return True
    return "placeholder" in value.lower()


def _sum_stats(stats_payload: list[Any]) -> int:
    total = 0
    for entry in stats_payload:
        if not isinstance(entry, (list, tuple)) or len(entry) < MIN_STATS_ENTRY_LENGTH:
            continue
        value = entry[1]
        if isinstance(value, (list, tuple)):
            value = value[0] if value else 0
        try:
            total += int(value or 0)
        except (TypeError, ValueError):
            continue
    return total


def _parse_datetime(value: Any) -> dt.datetime | None:
    if not value:
        return None
    if isinstance(value, dt.datetime):
        return value
    if not isinstance(value, str):
        return None
    if value.endswith("Z"):
        value = value.replace("Z", "+00:00")
    try:
        return dt.datetime.fromisoformat(value)
    except ValueError:
        return None


async def _get_json(client: httpx.AsyncClient, url: str, params: dict[str, Any]) -> Any:
    try:
        response = await client.get(url, params=params, headers=_auth_headers())
        response.raise_for_status()
    except (httpx.RequestError, httpx.HTTPStatusError) as exc:
        handle_http_error(exc, "Sentry API request", {"url": url})
    return response.json()


async def _fetch_project_id(client: httpx.AsyncClient) -> str | None:
    url = _sentry_url(f"/projects/{settings.sentry_org_slug}/{settings.sentry_project_slug}/")
    payload = await _get_json(client, url, {})
    if not isinstance(payload, dict):
        return None
    project_id = payload.get("id")
    if not project_id:
        return None
    return str(project_id)
