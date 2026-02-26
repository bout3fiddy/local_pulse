"""Database persistence for cost tracking."""

import json
import logging
from dataclasses import dataclass
from typing import Any, Protocol

from local_pulse.pipeline.metrics.cost_calculator_core import APICall, APIProvider
from local_pulse.pipeline.metrics.cost_totals import CostTotals

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PosterCostProviderSpec:
    """Mapping between provider key and poster_costs column pair."""

    provider_key: str
    cost_column: str
    calls_column: str


POSTER_COST_PROVIDER_SPECS: tuple[PosterCostProviderSpec, ...] = (
    PosterCostProviderSpec("openrouter", "llm_cost_usd", "llm_calls_count"),
    PosterCostProviderSpec("google_cse", "cse_cost_usd", "cse_calls_count"),
    PosterCostProviderSpec("google_places", "places_cost_usd", "places_calls_count"),
    PosterCostProviderSpec("firecrawl", "firecrawl_cost_usd", "firecrawl_calls_count"),
    PosterCostProviderSpec("spotify", "spotify_cost_usd", "spotify_calls_count"),
)
POSTER_COST_PROVIDER_KEYS = frozenset(spec.provider_key for spec in POSTER_COST_PROVIDER_SPECS)
POSTER_COST_PROVIDER_COST_COLUMNS = tuple(spec.cost_column for spec in POSTER_COST_PROVIDER_SPECS)
POSTER_COST_PROVIDER_CALL_COLUMNS = tuple(spec.calls_column for spec in POSTER_COST_PROVIDER_SPECS)
POSTER_COST_INCREMENT_COLUMNS = (
    ("total_cost_usd",)
    + POSTER_COST_PROVIDER_COST_COLUMNS
    + ("other_costs_usd", "tokens_input_total", "tokens_output_total")
    + POSTER_COST_PROVIDER_CALL_COLUMNS
    + ("other_calls_count",)
)


def _build_poster_cost_upsert_query() -> str:
    insert_columns = (
        ("poster_id", "total_cost_usd")
        + POSTER_COST_PROVIDER_COST_COLUMNS
        + ("other_costs_usd", "tokens_input_total", "tokens_output_total")
        + POSTER_COST_PROVIDER_CALL_COLUMNS
        + ("other_calls_count", "last_run_id", "last_updated")
    )
    value_placeholders = ", ".join(f"${index}" for index in range(1, len(insert_columns)))
    increment_assignments = ",\n                ".join(
        f"{column} = poster_costs.{column} + EXCLUDED.{column}"
        for column in POSTER_COST_INCREMENT_COLUMNS
    )

    return f"""
            INSERT INTO poster_costs (
                {", ".join(insert_columns)}
            ) VALUES ({value_placeholders}, NOW())
            ON CONFLICT (poster_id) DO UPDATE SET
                {increment_assignments},
                last_run_id = EXCLUDED.last_run_id,
                last_updated = NOW()
        """


class CostRepositoryProtocol(Protocol):
    """Protocol for cost data persistence."""

    async def save_api_calls(
        self,
        calls: list[APICall],
        poster_id: str,
        run_id: str,
        stage: str,
    ) -> None:
        """Save API calls to database."""
        ...

    async def update_poster_costs(
        self,
        poster_id: str,
        run_id: str,
        totals: dict[str, Any],
    ) -> None:
        """Update poster cost aggregates."""
        ...


class CostRepository:
    """
    Handles database persistence for cost data.

    Single Responsibility: Only database operations, no calculation or tracking logic.
    """

    PROVIDER_MAP = {
        APIProvider.OPENROUTER: "openrouter",
        APIProvider.GOOGLE_PLACES: "google_places",
        APIProvider.FIRECRAWL: "firecrawl",
        APIProvider.SPOTIFY: "spotify",
        APIProvider.TAVILY: "tavily",
        APIProvider.WIKIPEDIA: "wikipedia",
        APIProvider.EXA: "exa",
    }
    POSTER_COST_PROVIDER_SPECS = POSTER_COST_PROVIDER_SPECS
    POSTER_COST_PROVIDER_KEYS = POSTER_COST_PROVIDER_KEYS
    POSTER_COST_UPSERT_QUERY = _build_poster_cost_upsert_query()

    def __init__(
        self,
        telemetry_writer: "OpenRouterTelemetryWriter | None" = None,
    ) -> None:
        self._telemetry_writer = telemetry_writer or OpenRouterTelemetryWriter()

    async def save_api_calls(
        self,
        calls: list[APICall],
        poster_id: str,
        run_id: str,
        stage: str,
        conn: Any,
    ) -> None:
        insert_query = """
            INSERT INTO api_call_metrics (
                poster_id, run_id, stage, provider, model, operation,
                tokens_input, tokens_output, queries_count, cost_usd,
                metadata, duration_ms, success, error_message
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
        """

        for call in calls:
            provider_str = self.PROVIDER_MAP.get(call.provider, call.provider.value)
            stage_value = call.stage or stage
            await conn.execute(
                insert_query,
                poster_id,
                run_id,
                stage_value,
                provider_str,
                call.metadata.get("model"),
                call.metadata.get("operation"),
                call.metadata.get("input_tokens", 0),
                call.metadata.get("output_tokens", 0),
                call.metadata.get("queries", 0),
                float(call.cost),
                json.dumps(call.metadata),
                float(call.duration_ms),
                call.success,
                call.error_message,
            )

            if call.provider != APIProvider.OPENROUTER:
                continue

            await self._telemetry_writer.write(
                conn=conn,
                call=call,
                provider=provider_str,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage_value,
            )

    async def update_poster_costs(
        self,
        poster_id: str,
        run_id: str,
        totals: dict[str, Any],
        conn: Any,
    ) -> None:
        normalized_totals = CostTotals.from_mapping(totals)
        total_cost = normalized_totals.total_cost
        total_calls = normalized_totals.total_calls

        provider_cost_values = [
            normalized_totals.provider_cost(spec.provider_key)
            for spec in self.POSTER_COST_PROVIDER_SPECS
        ]
        provider_call_values = [
            normalized_totals.provider_calls(spec.provider_key)
            for spec in self.POSTER_COST_PROVIDER_SPECS
        ]
        other_cost = normalized_totals.other_cost(self.POSTER_COST_PROVIDER_KEYS)
        other_calls = normalized_totals.other_calls(self.POSTER_COST_PROVIDER_KEYS)

        query_args: list[Any] = [
            poster_id,
            total_cost,
            *provider_cost_values,
            float(other_cost),
            normalized_totals.tokens_input_total,
            normalized_totals.tokens_output_total,
            *provider_call_values,
            other_calls,
            run_id,
        ]
        await conn.execute(
            self.POSTER_COST_UPSERT_QUERY,
            *query_args,
        )

        logger.info(
            "Poster costs updated: poster_id=%s, total=$%.6f, calls=%s",
            poster_id,
            total_cost,
            total_calls,
        )


@dataclass(slots=True)
class OpenRouterTelemetryWriter:
    """Best-effort OpenRouter telemetry persistence."""

    telemetry_query: str = """
        INSERT INTO search_telemetry (
            event_name,
            route,
            anon_id,
            query,
            results_count,
            status,
            error_message,
            timezone,
            device_type,
            browser,
            language,
            ip_region,
            referrer,
            utm_source,
            utm_medium,
            utm_campaign,
            utm_term,
            utm_content,
            event_properties
        )
        VALUES (
            $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13,
            $14, $15, $16, $17, $18, $19::jsonb
        )
    """

    async def write(
        self,
        *,
        conn: Any,
        call: APICall,
        provider: str,
        poster_id: str,
        run_id: str,
        stage: str,
    ) -> None:
        event_properties = {
            "provider": provider,
            "model": call.metadata.get("model"),
            "operation": call.metadata.get("operation"),
            "input_tokens": call.metadata.get("input_tokens", 0),
            "output_tokens": call.metadata.get("output_tokens", 0),
            "total_tokens": call.metadata.get("input_tokens", 0)
            + call.metadata.get("output_tokens", 0),
            "cost_usd": float(call.cost),
            "poster_id": poster_id,
            "run_id": run_id,
            "stage": stage,
        }
        try:
            await conn.execute(
                self.telemetry_query,
                "openrouter_call_completed",
                f"/pipeline/{stage}",
                None,
                "",
                0,
                "success" if call.success else "error",
                call.error_message,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                json.dumps(event_properties),
            )
        except Exception as exc:  # noqa: BLE001 - best-effort telemetry
            logger.warning("Failed to record OpenRouter telemetry: %s", exc)
