"""Structured metadata dedupe service for Stage 1 ingestion."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import asyncpg

from local_pulse.ingestion.core.duplicate_checker import DuplicateMatch
from local_pulse.ingestion.core.types import IngestionMetadata
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

DEDUP_DATETIME_STRONG_MATCH_HOURS = 6.0
DEDUP_DATETIME_MEDIUM_MATCH_HOURS = 24.0
DEDUP_DATETIME_MEDIUM_MATCH_SCORE = 0.75
DEDUP_DATETIME_WEAK_MATCH_SCORE = 0.35

DEDUP_URL_EXACT_MATCH_SCORE = 0.95
DEDUP_TITLE_COMPONENT_WEIGHT = 0.42
DEDUP_VENUE_COMPONENT_WEIGHT = 0.26
DEDUP_CITY_COMPONENT_WEIGHT = 0.10
DEDUP_DATETIME_COMPONENT_WEIGHT = 0.22
DEDUP_MIN_STRUCTURED_SIGNALS_FOR_STRONG_MATCH = 2
DEDUP_SINGLE_SIGNAL_MAX_SCORE = 0.79

CANDIDATE_QUERY_SQL = """
    SELECT
        p.poster_id,
        e.event_datetime,
        CASE
            WHEN $1::text IS NULL THEN 0.0
            ELSE similarity(
                public.immutable_unaccent(COALESCE(LOWER(e.title), '')),
                public.immutable_unaccent($1::text)
            )
        END AS title_similarity,
        CASE
            WHEN $2::text IS NULL THEN 0.0
            ELSE similarity(
                public.immutable_unaccent(COALESCE(LOWER(e.location), '')),
                public.immutable_unaccent($2::text)
            )
        END AS venue_similarity,
        CASE
            WHEN $3::text IS NULL THEN 0.0
            ELSE similarity(
                public.immutable_unaccent(COALESCE(LOWER(e.location), '')),
                public.immutable_unaccent($3::text)
            )
        END AS city_similarity,
        CASE
            WHEN $4::text IS NULL THEN 0.0
            ELSE similarity(
                public.immutable_unaccent(COALESCE(LOWER(p.location_hint), '')),
                public.immutable_unaccent($4::text)
            )
        END AS location_similarity,
        CASE
            WHEN cardinality($5::text[]) > 0
             AND (
                LOWER(COALESCE(e.event_page_url, '')) = ANY($5::text[])
                OR LOWER(COALESCE(p.ticketing_url, '')) = ANY($5::text[])
                OR EXISTS (
                    SELECT 1
                    FROM unnest(COALESCE(p.user_provided_urls, ARRAY[]::text[])) AS item(url)
                    WHERE LOWER(item.url) = ANY($5::text[])
                )
             )
            THEN 1.0
            ELSE 0.0
        END AS url_exact_match,
        CASE
            WHEN $6::timestamptz IS NULL OR e.event_datetime IS NULL
            THEN NULL
            ELSE ABS(EXTRACT(EPOCH FROM (e.event_datetime - $6::timestamptz)) / 3600.0)
        END AS datetime_distance_hours
    FROM events e
    JOIN posters p ON p.poster_id = e.poster_id
    WHERE p.published = TRUE
      AND p.status <> 'failed'
      AND (
            (
                $1::text IS NOT NULL
                AND public.immutable_unaccent(COALESCE(LOWER(e.title), ''))
                    % public.immutable_unaccent($1::text)
            )
            OR (
                $2::text IS NOT NULL
                AND public.immutable_unaccent(COALESCE(LOWER(e.location), ''))
                    % public.immutable_unaccent($2::text)
            )
            OR (
                $3::text IS NOT NULL
                AND public.immutable_unaccent(COALESCE(LOWER(e.location), ''))
                    % public.immutable_unaccent($3::text)
            )
            OR (
                $4::text IS NOT NULL
                AND public.immutable_unaccent(COALESCE(LOWER(p.location_hint), ''))
                    % public.immutable_unaccent($4::text)
            )
            OR (
                cardinality($5::text[]) > 0
                AND (
                    LOWER(COALESCE(e.event_page_url, '')) = ANY($5::text[])
                    OR LOWER(COALESCE(p.ticketing_url, '')) = ANY($5::text[])
                    OR EXISTS (
                        SELECT 1
                        FROM unnest(COALESCE(p.user_provided_urls, ARRAY[]::text[])) AS item(url)
                        WHERE LOWER(item.url) = ANY($5::text[])
                    )
                )
            )
      )
      AND (
            $6::timestamptz IS NULL
            OR e.event_datetime IS NULL
            OR e.event_datetime BETWEEN
                ($6::timestamptz - make_interval(hours => $7::int))
                AND
                ($6::timestamptz + make_interval(hours => $7::int))
      )
    ORDER BY
        url_exact_match DESC,
        title_similarity DESC,
        venue_similarity DESC,
        e.updated_at DESC
    LIMIT $8
"""


@dataclass(frozen=True)
class DedupeInput:
    """Normalized dedupe inputs used by SQL candidate search."""

    event_title: str | None
    event_datetime: datetime | None
    venue_name: str | None
    venue_city: str | None
    location_hint: str | None
    urls: list[str]

    @property
    def has_signals(self) -> bool:
        return bool(
            self.event_title
            or self.event_datetime
            or self.venue_name
            or self.venue_city
            or self.location_hint
            or self.urls
        )


def _normalize_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(value.strip().split()).lower()
    return normalized or None


def _normalize_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _normalize_urls(metadata: IngestionMetadata) -> list[str]:
    url_set: set[str] = set()
    if metadata.ticketing_url:
        normalized = metadata.ticketing_url.strip().lower()
        if normalized:
            url_set.add(normalized)
    for raw_url in metadata.user_provided_urls or []:
        normalized = str(raw_url).strip().lower()
        if normalized:
            url_set.add(normalized)
    return sorted(url_set)


def _build_dedupe_input(metadata: IngestionMetadata) -> DedupeInput:
    return DedupeInput(
        event_title=_normalize_text(metadata.event_title),
        event_datetime=_normalize_datetime(metadata.event_datetime),
        venue_name=_normalize_text(metadata.venue_name),
        venue_city=_normalize_text(metadata.venue_city),
        location_hint=_normalize_text(metadata.location_hint),
        urls=_normalize_urls(metadata),
    )


def _to_float(value: Any) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


@dataclass(frozen=True)
class DedupeScoreWeights:
    """Weight configuration for structured dedupe scoring."""

    title: float = DEDUP_TITLE_COMPONENT_WEIGHT
    venue: float = DEDUP_VENUE_COMPONENT_WEIGHT
    city: float = DEDUP_CITY_COMPONENT_WEIGHT
    datetime: float = DEDUP_DATETIME_COMPONENT_WEIGHT
    datetime_strong_match_hours: float = DEDUP_DATETIME_STRONG_MATCH_HOURS
    datetime_medium_match_hours: float = DEDUP_DATETIME_MEDIUM_MATCH_HOURS
    datetime_medium_match_score: float = DEDUP_DATETIME_MEDIUM_MATCH_SCORE
    datetime_weak_match_score: float = DEDUP_DATETIME_WEAK_MATCH_SCORE
    url_exact_match_floor: float = DEDUP_URL_EXACT_MATCH_SCORE
    min_structured_signals_for_strong_match: int = DEDUP_MIN_STRUCTURED_SIGNALS_FOR_STRONG_MATCH
    single_signal_max_score: float = DEDUP_SINGLE_SIGNAL_MAX_SCORE


@dataclass(frozen=True)
class DedupeCandidate:
    """Typed projection of SQL candidate similarity fields."""

    poster_id: str
    title_similarity: float
    venue_similarity: float
    city_similarity: float
    location_similarity: float
    url_exact_match: float
    datetime_distance_hours: float | None

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> DedupeCandidate:
        datetime_distance_raw = row.get("datetime_distance_hours")
        datetime_distance = (
            _to_float(datetime_distance_raw) if datetime_distance_raw is not None else None
        )
        return cls(
            poster_id=str(row.get("poster_id") or ""),
            title_similarity=_to_float(row.get("title_similarity")),
            venue_similarity=_to_float(row.get("venue_similarity")),
            city_similarity=_to_float(row.get("city_similarity")),
            location_similarity=_to_float(row.get("location_similarity")),
            url_exact_match=_to_float(row.get("url_exact_match")),
            datetime_distance_hours=datetime_distance,
        )


class StructuredDedupeCandidateQuery:
    """Dedicated SQL query component for structured dedupe candidate retrieval."""

    def __init__(self, db_pool: asyncpg.Pool) -> None:
        self._db_pool = db_pool

    async def fetch_candidates(
        self,
        *,
        dedupe_input: DedupeInput,
        date_window_hours: int,
        max_candidates: int,
    ) -> list[DedupeCandidate]:
        async with self._db_pool.acquire() as conn:
            rows = await conn.fetch(
                CANDIDATE_QUERY_SQL,
                dedupe_input.event_title,
                dedupe_input.venue_name,
                dedupe_input.venue_city,
                dedupe_input.location_hint,
                dedupe_input.urls,
                dedupe_input.event_datetime,
                date_window_hours,
                max_candidates,
            )
        return [DedupeCandidate.from_row(row) for row in rows]


class StructuredDedupeScorer:
    """Dedicated scoring policy for structured dedupe candidates."""

    def __init__(self, *, weights: DedupeScoreWeights | None = None) -> None:
        self._weights = weights or DedupeScoreWeights()

    def compute_score(
        self,
        *,
        candidate: DedupeCandidate,
        dedupe_input: DedupeInput,
        date_window_hours: float,
    ) -> float:
        metadata_components: list[tuple[float, float]] = []

        if dedupe_input.event_title is not None:
            metadata_components.append((self._weights.title, min(candidate.title_similarity, 1.0)))

        if dedupe_input.venue_name is not None or dedupe_input.location_hint is not None:
            metadata_components.append(
                (
                    self._weights.venue,
                    min(max(candidate.venue_similarity, candidate.location_similarity), 1.0),
                )
            )

        if dedupe_input.venue_city is not None:
            metadata_components.append((self._weights.city, min(candidate.city_similarity, 1.0)))

        datetime_similarity = self.datetime_similarity(
            dedupe_input=dedupe_input,
            datetime_distance_hours=candidate.datetime_distance_hours,
            date_window_hours=date_window_hours,
        )
        if datetime_similarity is not None:
            metadata_components.append((self._weights.datetime, datetime_similarity))

        metadata_score = 0.0
        if metadata_components:
            weighted_sum = sum(weight * component for weight, component in metadata_components)
            total_weight = sum(weight for weight, _ in metadata_components)
            if total_weight > 0.0:
                metadata_score = weighted_sum / total_weight

        if candidate.url_exact_match >= 1.0:
            return max(metadata_score, self._weights.url_exact_match_floor)

        if len(metadata_components) < self._weights.min_structured_signals_for_strong_match:
            return min(metadata_score, self._weights.single_signal_max_score)

        return min(metadata_score, 1.0)

    def datetime_similarity(
        self,
        *,
        dedupe_input: DedupeInput,
        datetime_distance_hours: float | None,
        date_window_hours: float,
    ) -> float | None:
        if dedupe_input.event_datetime is None or datetime_distance_hours is None:
            return None

        if datetime_distance_hours <= self._weights.datetime_strong_match_hours:
            return 1.0
        if datetime_distance_hours <= self._weights.datetime_medium_match_hours:
            return self._weights.datetime_medium_match_score
        if datetime_distance_hours <= date_window_hours:
            return self._weights.datetime_weak_match_score
        return 0.0


class StructuredDedupeService:
    """Find strong duplicate matches using direct structured event metadata."""

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        *,
        candidate_query: StructuredDedupeCandidateQuery | None = None,
        scorer: StructuredDedupeScorer | None = None,
    ) -> None:
        self._db_pool = db_pool
        self._candidate_query = candidate_query or StructuredDedupeCandidateQuery(db_pool)
        self._scorer = scorer or StructuredDedupeScorer()

    async def find_best_match(self, metadata: IngestionMetadata) -> DuplicateMatch | None:
        dedupe_input = _build_dedupe_input(metadata)
        if not dedupe_input.has_signals:
            return None

        rows = await self._fetch_candidates(dedupe_input)
        if not rows:
            return None

        best_match: DuplicateMatch | None = None
        best_score = 0.0
        for row in rows:
            score = self._compute_score(row=row, dedupe_input=dedupe_input)
            if score > best_score:
                best_score = score
                candidate = self._coerce_candidate(row)
                best_match = DuplicateMatch(
                    poster_id=candidate.poster_id,
                    similarity=score,
                )

        if best_match is None:
            return None
        threshold = float(settings.dedup_strong_match_threshold)
        if best_score < threshold:
            return None
        logger.info(
            "Structured dedupe strong match poster_id=%s score=%.3f threshold=%.3f",
            best_match.poster_id,
            best_score,
            threshold,
        )
        return best_match

    async def _fetch_candidates(self, dedupe_input: DedupeInput) -> list[DedupeCandidate]:
        return await self._candidate_query.fetch_candidates(
            dedupe_input=dedupe_input,
            date_window_hours=int(settings.dedup_date_window_hours),
            max_candidates=int(settings.dedup_max_candidates),
        )

    def _compute_score(
        self,
        *,
        row: DedupeCandidate | Mapping[str, Any],
        dedupe_input: DedupeInput,
    ) -> float:
        candidate = self._coerce_candidate(row)
        return self._scorer.compute_score(
            candidate=candidate,
            dedupe_input=dedupe_input,
            date_window_hours=float(settings.dedup_date_window_hours),
        )

    def _datetime_similarity(
        self,
        *,
        dedupe_input: DedupeInput,
        datetime_distance_hours: float | None,
    ) -> float | None:
        return self._scorer.datetime_similarity(
            dedupe_input=dedupe_input,
            datetime_distance_hours=datetime_distance_hours,
            date_window_hours=float(settings.dedup_date_window_hours),
        )

    @staticmethod
    def _coerce_candidate(row: DedupeCandidate | Mapping[str, Any]) -> DedupeCandidate:
        if isinstance(row, DedupeCandidate):
            return row
        return DedupeCandidate.from_row(row)
