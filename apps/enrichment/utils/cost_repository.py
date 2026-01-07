"""Database persistence for cost tracking."""

import json
import logging
from typing import Any, Protocol

from apps.enrichment.utils.cost_calculator_core import APICall, APIProvider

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

    async def update_poster_costs(
        self,
        poster_id: str,
        run_id: str,
        totals: dict[str, Any],
        conn: Any,
    ) -> None:
        llm_cost = totals["costs_by_provider"].get("openrouter", 0.0)
        cse_cost = totals["costs_by_provider"].get("google_cse", 0.0)
        places_cost = totals["costs_by_provider"].get("google_places", 0.0)
        firecrawl_cost = totals["costs_by_provider"].get("firecrawl", 0.0)
        spotify_cost = totals["costs_by_provider"].get("spotify", 0.0)
        other_cost = (
            totals["total_cost"] - llm_cost - cse_cost - places_cost - firecrawl_cost - spotify_cost
        )

        llm_calls = totals["calls_by_provider"].get("openrouter", 0)
        cse_calls = totals["calls_by_provider"].get("google_cse", 0)
        places_calls = totals["calls_by_provider"].get("google_places", 0)
        firecrawl_calls = totals["calls_by_provider"].get("firecrawl", 0)
        spotify_calls = totals["calls_by_provider"].get("spotify", 0)
        other_calls = (
            totals["total_calls"]
            - llm_calls
            - cse_calls
            - places_calls
            - firecrawl_calls
            - spotify_calls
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
            float(totals["total_cost"]),
            float(llm_cost),
            float(cse_cost),
            float(places_cost),
            float(firecrawl_cost),
            float(spotify_cost),
            float(other_cost),
            totals["tokens_input_total"],
            totals["tokens_output_total"],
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
            float(totals["total_cost"]),
            totals["total_calls"],
        )
