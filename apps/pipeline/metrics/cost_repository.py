"""Database persistence for cost tracking."""

import json
import logging
from dataclasses import dataclass
from typing import Any, Protocol

from apps.pipeline.metrics.cost_calculator_core import APICall, APIProvider

logger = logging.getLogger(__name__)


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
        costs_by_provider = totals.get("costs_by_provider") or {}
        calls_by_provider = totals.get("calls_by_provider") or {}

        total_cost = float(totals.get("total_cost", 0.0))
        total_calls = int(totals.get("total_calls", 0))

        llm_cost = float(costs_by_provider.get("openrouter", 0.0))
        cse_cost = float(costs_by_provider.get("google_cse", 0.0))
        places_cost = float(costs_by_provider.get("google_places", 0.0))
        firecrawl_cost = float(costs_by_provider.get("firecrawl", 0.0))
        spotify_cost = float(costs_by_provider.get("spotify", 0.0))
        other_cost = total_cost - llm_cost - cse_cost - places_cost - firecrawl_cost - spotify_cost

        llm_calls = int(calls_by_provider.get("openrouter", 0))
        cse_calls = int(calls_by_provider.get("google_cse", 0))
        places_calls = int(calls_by_provider.get("google_places", 0))
        firecrawl_calls = int(calls_by_provider.get("firecrawl", 0))
        spotify_calls = int(calls_by_provider.get("spotify", 0))
        other_calls = (
            total_calls - llm_calls - cse_calls - places_calls - firecrawl_calls - spotify_calls
        )

        upsert_query = """
            INSERT INTO poster_costs (
                poster_id, total_cost_usd, llm_cost_usd, cse_cost_usd,
                places_cost_usd, firecrawl_cost_usd, spotify_cost_usd, other_costs_usd,
                tokens_input_total, tokens_output_total,
                llm_calls_count, cse_calls_count, places_calls_count,
                firecrawl_calls_count, spotify_calls_count, other_calls_count,
                last_run_id, last_updated
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, NOW())
            ON CONFLICT (poster_id) DO UPDATE SET
                total_cost_usd = poster_costs.total_cost_usd + EXCLUDED.total_cost_usd,
                llm_cost_usd = poster_costs.llm_cost_usd + EXCLUDED.llm_cost_usd,
                cse_cost_usd = poster_costs.cse_cost_usd + EXCLUDED.cse_cost_usd,
                places_cost_usd = poster_costs.places_cost_usd + EXCLUDED.places_cost_usd,
                firecrawl_cost_usd = poster_costs.firecrawl_cost_usd + EXCLUDED.firecrawl_cost_usd,
                spotify_cost_usd = poster_costs.spotify_cost_usd + EXCLUDED.spotify_cost_usd,
                other_costs_usd = poster_costs.other_costs_usd + EXCLUDED.other_costs_usd,
                tokens_input_total = poster_costs.tokens_input_total + EXCLUDED.tokens_input_total,
                tokens_output_total = poster_costs.tokens_output_total + EXCLUDED.tokens_output_total,
                llm_calls_count = poster_costs.llm_calls_count + EXCLUDED.llm_calls_count,
                cse_calls_count = poster_costs.cse_calls_count + EXCLUDED.cse_calls_count,
                places_calls_count = poster_costs.places_calls_count + EXCLUDED.places_calls_count,
                firecrawl_calls_count = poster_costs.firecrawl_calls_count + EXCLUDED.firecrawl_calls_count,
                spotify_calls_count = poster_costs.spotify_calls_count + EXCLUDED.spotify_calls_count,
                other_calls_count = poster_costs.other_calls_count + EXCLUDED.other_calls_count,
                last_run_id = EXCLUDED.last_run_id,
                last_updated = NOW()
        """

        await conn.execute(
            upsert_query,
            poster_id,
            total_cost,
            llm_cost,
            cse_cost,
            places_cost,
            firecrawl_cost,
            spotify_cost,
            float(other_cost),
            int(totals.get("tokens_input_total", 0)),
            int(totals.get("tokens_output_total", 0)),
            llm_calls,
            cse_calls,
            places_calls,
            firecrawl_calls,
            spotify_calls,
            other_calls,
            run_id,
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
