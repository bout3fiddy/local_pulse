"""Database operations for Sentry reliability rollups."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import asyncpg

from local_pulse.admin_platform.analytics_platform.repositories.persistence_templates import (
    ReplaceRowsSpec,
    execute_replace_rows,
    execute_rowcount_upsert,
)

PROJECT_STATS_UPSERT_QUERY = """
    INSERT INTO ops_sentry_project_stats_daily (
        day,
        project_slug,
        error_events_count,
        transaction_events_count,
        updated_at
    )
    VALUES ($1, $2, $3, $4, now())
    ON CONFLICT (day, project_slug) DO UPDATE
    SET
        error_events_count = EXCLUDED.error_events_count,
        transaction_events_count = EXCLUDED.transaction_events_count,
        updated_at = EXCLUDED.updated_at
"""

TOP_ISSUES_REPLACE_SPEC = ReplaceRowsSpec(
    delete_query="""
        DELETE FROM ops_sentry_top_issues_daily
        WHERE day = $1 AND project_slug = $2
    """,
    insert_query="""
        INSERT INTO ops_sentry_top_issues_daily (
            day,
            issue_id,
            project_slug,
            title,
            count,
            first_seen,
            last_seen,
            is_unresolved,
            permalink,
            short_id,
            level,
            culprit,
            platform,
            user_count,
            type,
            updated_at
        )
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, now())
    """,
)


def _map_issue_row(issue: SentryIssueRow) -> tuple[object, ...]:
    return (
        issue.day,
        issue.issue_id,
        issue.project_slug,
        issue.title,
        issue.count,
        issue.first_seen,
        issue.last_seen,
        issue.is_unresolved,
        issue.permalink,
        issue.short_id,
        issue.level,
        issue.culprit,
        issue.platform,
        issue.user_count,
        issue.type,
    )


@dataclass(frozen=True)
class SentryProjectStatsRow:
    day: dt.date
    project_slug: str
    error_events_count: int
    transaction_events_count: int


@dataclass(frozen=True)
class SentryIssueRow:
    day: dt.date
    issue_id: str
    project_slug: str
    title: str
    count: int
    first_seen: dt.datetime | None
    last_seen: dt.datetime | None
    is_unresolved: bool
    # New fields for enhanced dashboard
    permalink: str | None = None
    short_id: str | None = None
    level: str | None = None  # fatal, error, warning, info
    culprit: str | None = None  # Function/location causing the error
    platform: str | None = None  # python, javascript, etc.
    user_count: int = 0  # Number of affected users
    type: str | None = None  # error, csp, etc.


class SentryRepository:
    """Persistence for Sentry rollups."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def upsert_project_stats(self, row: SentryProjectStatsRow) -> int:
        return await execute_rowcount_upsert(
            self._pool,
            query=PROJECT_STATS_UPSERT_QUERY,
            args=(
                row.day,
                row.project_slug,
                row.error_events_count,
                row.transaction_events_count,
            ),
        )

    async def replace_top_issues(
        self, day: dt.date, project_slug: str, issues: list[SentryIssueRow]
    ) -> int:
        return await execute_replace_rows(
            self._pool,
            spec=TOP_ISSUES_REPLACE_SPEC,
            delete_args=(day, project_slug),
            rows=issues,
            mapper=_map_issue_row,
        )
