"""Sentry ingestion service for reliability rollups."""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import httpx

from local_pulse.admin_platform.analytics_platform.repositories.sentry_repository import (
    SentryIssueRow,
    SentryProjectStatsRow,
    SentryRepository,
)
from local_pulse.shared.http_client import async_http_client, handle_http_error
from local_pulse.shared.settings import settings

MIN_STATS_ENTRY_LENGTH = 2
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SentryIngestResult:
    day: dt.date
    project_rows: int
    issue_rows: int


@dataclass(frozen=True)
class ParsedSentryIssue:
    issue_id: str
    title: str
    count: int
    first_seen: dt.datetime | None
    last_seen: dt.datetime | None
    is_unresolved: bool
    permalink: str | None
    short_id: str | None
    level: str | None
    culprit: str | None
    platform: str | None
    user_count: int
    issue_type: str | None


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
        start, end = _day_bounds(day)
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
        start, end = _day_bounds(day)
        url = _sentry_url(f"/organizations/{settings.sentry_org_slug}/issues/")
        params = {
            "project": project_id,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "sort": "freq",
            "limit": str(limit),
            "query": "",
        }
        payload = await _get_json(client, url, params)
        if not isinstance(payload, list):
            return []
        issues: list[SentryIssueRow] = []
        for issue in payload[:limit]:
            parsed_issue = _parse_sentry_issue(issue)
            if parsed_issue is None:
                continue
            issues.append(
                _build_sentry_issue_row(
                    day=day,
                    project_slug=settings.sentry_project_slug,
                    issue=parsed_issue,
                )
            )
        return issues


def _sentry_url(path: str) -> str:
    base = settings.sentry_api_base_url.rstrip("/")
    return f"{base}{path}"


def _auth_headers() -> dict[str, str]:
    token = settings.sentry_api_token or ""
    return {"Authorization": f"Bearer {token}"}


def _day_bounds(day: dt.date) -> tuple[dt.datetime, dt.datetime]:
    start = dt.datetime.combine(day, dt.time.min, tzinfo=dt.timezone.utc)
    end = start + dt.timedelta(days=1)
    return start, end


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


def _parse_sentry_issue(payload: Any) -> ParsedSentryIssue | None:
    if not isinstance(payload, dict):
        return None

    issue_id = _required_issue_text(payload, "id")
    title = _required_issue_text(payload, "title")
    if not issue_id or not title:
        return None

    status = _optional_issue_text(payload, "status") or ""
    return ParsedSentryIssue(
        issue_id=issue_id,
        title=title,
        count=_issue_int(payload, "count"),
        first_seen=_parse_datetime(payload.get("firstSeen")),
        last_seen=_parse_datetime(payload.get("lastSeen")),
        is_unresolved=status == "unresolved",
        permalink=_optional_issue_text(payload, "permalink"),
        short_id=_optional_issue_text(payload, "shortId"),
        level=_optional_issue_text(payload, "level"),
        culprit=_optional_issue_text(payload, "culprit"),
        platform=_optional_issue_text(payload, "platform"),
        user_count=_issue_int(payload, "userCount"),
        issue_type=_optional_issue_text(payload, "type"),
    )


def _build_sentry_issue_row(
    *,
    day: dt.date,
    project_slug: str,
    issue: ParsedSentryIssue,
) -> SentryIssueRow:
    return SentryIssueRow(
        day=day,
        issue_id=issue.issue_id,
        project_slug=project_slug,
        title=issue.title,
        count=issue.count,
        first_seen=issue.first_seen,
        last_seen=issue.last_seen,
        is_unresolved=issue.is_unresolved,
        permalink=issue.permalink,
        short_id=issue.short_id,
        level=issue.level,
        culprit=issue.culprit,
        platform=issue.platform,
        user_count=issue.user_count,
        type=issue.issue_type,
    )


def _required_issue_text(payload: dict[str, Any], field: str) -> str:
    value = payload.get(field)
    if value is None:
        return ""
    return str(value).strip()


def _optional_issue_text(payload: dict[str, Any], field: str) -> str | None:
    value = payload.get(field)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _issue_int(payload: dict[str, Any], field: str) -> int:
    value = payload.get(field)
    if value is None:
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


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


@dataclass(frozen=True)
class StacktraceFrame:
    """A single frame in a stacktrace."""

    filename: str
    function: str
    lineno: int | None
    colno: int | None
    context_line: str | None
    pre_context: list[str]
    post_context: list[str]
    in_app: bool


@dataclass(frozen=True)
class ExceptionValue:
    """An exception with its stacktrace."""

    type: str
    value: str
    frames: list[StacktraceFrame]


@dataclass(frozen=True)
class SentryIssueTrace:
    """Trace data for a Sentry issue."""

    issue_id: str
    event_id: str
    title: str
    message: str | None
    platform: str | None
    timestamp: str | None
    exceptions: list[ExceptionValue]
    tags: dict[str, str]
    contexts: dict[str, Any]


@dataclass(frozen=True)
class LatestEventEnvelope:
    """Normalized top-level Sentry latest-event envelope."""

    event_id: str
    title: str
    message: str | None
    platform: str | None
    timestamp: str | None
    entries: list[dict[str, Any]]
    tags: list[dict[str, Any]]
    contexts: dict[str, Any]


class SentryTraceError(Exception):
    """Error fetching Sentry issue trace."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


async def fetch_issue_latest_event(issue_id: str) -> SentryIssueTrace:
    """Fetch the latest event for a Sentry issue including stacktrace."""
    token = settings.sentry_api_token
    if not token or _is_placeholder(token):
        raise SentryTraceError("Sentry API token not configured")

    org_slug = settings.sentry_org_slug
    # Use organization-scoped endpoint for newer auth tokens
    url = _sentry_url(f"/organizations/{org_slug}/issues/{issue_id}/events/latest/")

    async with async_http_client(timeout=15.0) as client:
        try:
            response = await client.get(url, headers=_auth_headers())
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise SentryTraceError(
                f"Sentry API error: {exc.response.status_code} - {exc.response.text[:200]}",
                status_code=exc.response.status_code,
            ) from exc
        except httpx.RequestError as exc:
            raise SentryTraceError(f"Network error: {exc}") from exc

    if not isinstance(payload, dict):
        raise SentryTraceError("Invalid response format from Sentry API")

    envelope = _extract_event_envelope(payload)
    exceptions, skipped_frames = _extract_exceptions_from_entries(envelope.entries)
    tags = _extract_tags_map(envelope.tags)
    if skipped_frames:
        logger.warning(
            "Sentry trace parser skipped %s frame(s) for issue %s due to unsupported frame shape.",
            skipped_frames,
            issue_id,
        )

    return SentryIssueTrace(
        issue_id=issue_id,
        event_id=envelope.event_id,
        title=envelope.title,
        message=envelope.message,
        platform=envelope.platform,
        timestamp=envelope.timestamp,
        exceptions=exceptions,
        tags=tags,
        contexts=envelope.contexts,
    )


def _extract_event_envelope(payload: dict[str, Any]) -> LatestEventEnvelope:
    event_id = payload.get("eventID")
    if not isinstance(event_id, str) or not event_id:
        raise SentryTraceError("Sentry latest event payload missing eventID")

    entries = payload.get("entries")
    normalized_entries = (
        [entry for entry in entries if isinstance(entry, dict)] if isinstance(entries, list) else []
    )

    tags = payload.get("tags")
    normalized_tags = (
        [tag for tag in tags if isinstance(tag, dict)] if isinstance(tags, list) else []
    )

    contexts = payload.get("contexts")
    normalized_contexts = contexts if isinstance(contexts, dict) else {}

    message = payload.get("message")
    normalized_message = str(message) if message is not None else None

    platform = payload.get("platform")
    normalized_platform = str(platform) if platform is not None else None

    timestamp = payload.get("dateCreated")
    normalized_timestamp = timestamp if isinstance(timestamp, str) and timestamp else None

    return LatestEventEnvelope(
        event_id=event_id,
        title=str(payload.get("title") or ""),
        message=normalized_message,
        platform=normalized_platform,
        timestamp=normalized_timestamp,
        entries=normalized_entries,
        tags=normalized_tags,
        contexts=normalized_contexts,
    )


def _extract_exceptions_from_entries(
    entries: list[dict[str, Any]],
) -> tuple[list[ExceptionValue], int]:
    exceptions: list[ExceptionValue] = []
    skipped_frames = 0
    for entry in entries:
        if entry.get("type") != "exception":
            continue
        data = entry.get("data") or {}
        values = data.get("values") or []
        for exc_value in values:
            exc_type = str(exc_value.get("type") or "Exception")
            exc_msg = str(exc_value.get("value") or "")
            stacktrace = exc_value.get("stacktrace") or {}
            raw_frames = stacktrace.get("frames") or []

            frames: list[StacktraceFrame] = []
            for frame in raw_frames:
                normalized = _normalize_stacktrace_frame(frame)
                if normalized is None:
                    skipped_frames += 1
                    continue
                frames.append(normalized)

            exceptions.append(ExceptionValue(type=exc_type, value=exc_msg, frames=frames))

    return exceptions, skipped_frames


def _extract_tags_map(tags: list[dict[str, Any]]) -> dict[str, str]:
    normalized_tags: dict[str, str] = {}
    for tag in tags:
        key = tag.get("key")
        value = tag.get("value")
        if key and value:
            normalized_tags[str(key)] = str(value)
    return normalized_tags


def _normalize_stacktrace_frame(frame: Any) -> StacktraceFrame | None:
    if not isinstance(frame, dict):
        return None

    frame_keys = (
        "filename",
        "function",
        "lineno",
        "colno",
        "context_line",
        "pre_context",
        "post_context",
        "in_app",
        "absPath",
        "lineNo",
        "colNo",
        "contextLine",
        "preContext",
        "postContext",
        "inApp",
    )
    if not any(key in frame for key in frame_keys):
        return None

    lineno = frame.get("lineno")
    if lineno is None:
        lineno = frame.get("lineNo")

    colno = frame.get("colno")
    if colno is None:
        colno = frame.get("colNo")

    context_line = frame.get("context_line")
    if context_line is None:
        context_line = frame.get("contextLine")

    pre_context = frame.get("pre_context")
    if pre_context is None:
        pre_context = frame.get("preContext")

    post_context = frame.get("post_context")
    if post_context is None:
        post_context = frame.get("postContext")

    in_app = bool(frame.get("in_app")) if "in_app" in frame else bool(frame.get("inApp", True))

    return StacktraceFrame(
        filename=str(frame.get("filename") or frame.get("absPath") or ""),
        function=str(frame.get("function") or "<unknown>"),
        lineno=lineno,
        colno=colno,
        context_line=context_line,
        pre_context=_as_string_list(pre_context),
        post_context=_as_string_list(post_context),
        in_app=in_app,
    )


def _as_string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value]
