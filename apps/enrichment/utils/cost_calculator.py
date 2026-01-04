"""
Cost Calculator Utility - API Usage Cost Tracking and Calculation

Purpose:
    Comprehensive cost tracking utility for all API providers used in the enrichment
    pipeline. Provides real-time cost calculation, usage monitoring, and budget
    management across OpenRouter, Google Places, Spotify, and other APIs.

Design Principles:
    - SRP: Separated into CostCalculator (pure), CostTracker (in-memory), CostRepository (DB)
    - DIP: CostTracker depends on CostRepository abstraction for persistence
    - OCP: Pricing is externalized to pricing.py - add new models without code changes
    - Testability: Each component can be tested independently

Critical Components:
    - CostCalculator: Pure functions for cost calculation (no state, no side effects)
    - CostTracker: In-memory tracking of API calls
    - CostRepository: Database persistence for cost data
    - APIProvider: Enum defining supported API providers

Example Usage:
    from apps.enrichment.utils.cost_calculator import CostTracker, APIProvider, CostCalculator

    # Pure calculation (no side effects)
    cost = CostCalculator.calculate_openrouter_cost(
        model="google/gemini-2.5-pro",
        input_tokens=1000,
        output_tokens=500
    )

    # Track with in-memory tracker
    tracker = CostTracker()
    tracker.track_api_call(APIProvider.OPENROUTER, cost, {"model": "gemini-2.5-pro"})

    # Add new model at runtime (OCP - no code changes needed)
    from apps.enrichment.pricing import register_openrouter_model
    register_openrouter_model("new-provider/new-model", 0.5, 1.5)
"""

import json
import logging
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Protocol

from apps.enrichment.pricing import (
    FIRECRAWL_PRICING,
    SPOTIFY_PRICING,
    get_model_pricing,
    get_places_operation_pricing,
)
from apps.shared.constants import (
    GOOGLE_PLACES_TIER_1M,
    GOOGLE_PLACES_TIER_5M,
    GOOGLE_PLACES_TIER_100K,
    GOOGLE_PLACES_TIER_500K,
)

# =============================================================================
# Google Places Pricing Tiers (OCP - Data-Driven Configuration)
# =============================================================================
# Each tier defines: (threshold, pricing_key)
# To add new tiers: simply add entries here - no code changes needed
# Tiers are checked in order; first match wins (ascending order by threshold)
GOOGLE_PLACES_PRICING_TIERS: list[tuple[int, str]] = [
    (GOOGLE_PLACES_TIER_100K, "0_to_100k"),
    (GOOGLE_PLACES_TIER_500K, "100k_to_500k"),
    (GOOGLE_PLACES_TIER_1M, "500k_to_1m"),
    (GOOGLE_PLACES_TIER_5M, "1m_to_5m"),
]
GOOGLE_PLACES_DEFAULT_TIER_KEY = "5m_plus"

logger = logging.getLogger(__name__)


# =============================================================================
# Firecrawl Operation Cost Calculators (OCP - Strategy Pattern)
# =============================================================================
# Each operation type has its own calculator. To add new operation types,
# create a new class implementing FirecrawlOperationCalculator and register it.
# No modification to calculate_firecrawl_cost() needed.


class FirecrawlOperationCalculator(ABC):
    """Abstract base class for Firecrawl operation cost calculators."""

    @abstractmethod
    def calculate(
        self,
        pricing: dict[str, Any],
        pages: int,
        *,
        has_pdf: bool = False,
        pdf_pages: int = 0,
        stealth_mode: bool = False,
    ) -> float:
        """Calculate cost for this operation type."""
        ...


class ScrapeCostCalculator(FirecrawlOperationCalculator):
    """Cost calculator for Firecrawl scrape operations."""

    def calculate(
        self,
        pricing: dict[str, Any],
        pages: int,
        *,
        has_pdf: bool = False,
        pdf_pages: int = 0,
        stealth_mode: bool = False,
    ) -> float:
        cost = pricing["base_cost"] * pages
        if has_pdf:
            cost += pricing["pdf_page_cost"] * pdf_pages
        if stealth_mode:
            cost *= pricing["stealth_multiplier"]
        return cost


class ExtractCostCalculator(FirecrawlOperationCalculator):
    """Cost calculator for Firecrawl extract operations."""

    def calculate(
        self,
        pricing: dict[str, Any],
        pages: int,  # noqa: ARG002
        *,
        has_pdf: bool = False,  # noqa: ARG002
        pdf_pages: int = 0,  # noqa: ARG002
        stealth_mode: bool = False,  # noqa: ARG002
    ) -> float:
        return pricing["base_cost_per_token"] * 1000


class SearchCostCalculator(FirecrawlOperationCalculator):
    """Cost calculator for Firecrawl search operations."""

    def calculate(
        self,
        pricing: dict[str, Any],
        pages: int,
        *,
        has_pdf: bool = False,  # noqa: ARG002
        pdf_pages: int = 0,  # noqa: ARG002
        stealth_mode: bool = False,
    ) -> float:
        cost = pricing["base_cost"] * pages
        if stealth_mode:
            cost *= pricing["stealth_multiplier"]
        return cost


# Registry of operation calculators - add new operations here without modifying
# calculate_firecrawl_cost()
FIRECRAWL_OPERATION_CALCULATORS: dict[str, FirecrawlOperationCalculator] = {
    "scrape": ScrapeCostCalculator(),
    "extract": ExtractCostCalculator(),
    "search": SearchCostCalculator(),
}

# Default cost when operation type is unknown
FIRECRAWL_DEFAULT_COST = 0.005


# =============================================================================
# API Provider Enum
# =============================================================================


class APIProvider(Enum):
    """Supported API providers with their identifiers."""

    OPENROUTER = "openrouter"
    TAVILY = "tavily"
    GOOGLE_PLACES = "google_places"
    PHOTON = "photon"
    WIKIPEDIA = "wikipedia"
    SPOTIFY = "spotify"
    FIRECRAWL = "firecrawl"
    EXA = "exa"


# =============================================================================
# Pricing Constants
# =============================================================================
# NOTE: Pricing data is externalized to apps/enrichment/pricing.py
# This follows OCP - add new models by updating pricing.py, not this file.
# Imports: get_model_pricing, get_places_operation_pricing, SPOTIFY_PRICING, FIRECRAWL_PRICING


# =============================================================================
# Exceptions
# =============================================================================


class CostCalculationError(Exception):
    """Raised when cost calculation fails."""

    pass


# =============================================================================
# Data Classes
# =============================================================================


@dataclass
class APICall:
    """Represents a single API call with cost and metadata."""

    provider: APIProvider
    timestamp: datetime
    cost: float
    metadata: dict[str, Any] = field(default_factory=dict)
    duration_ms: float = 0.0
    success: bool = True
    error_message: str | None = None
    poster_id: str | None = None
    run_id: str | None = None
    stage: str | None = None


# =============================================================================
# CostCalculator - Pure Functions (SRP: Only calculate costs)
# =============================================================================


class CostCalculator:
    """
    Pure cost calculation functions.

    Single Responsibility: Calculate costs without side effects.
    All methods are static - no state, no mutation.
    """

    @staticmethod
    def calculate_openrouter_cost(
        model: str,
        input_tokens: int,
        output_tokens: int,
        images: int = 0,
    ) -> float:
        """
        Calculate cost for OpenRouter API call.

        Uses externalized pricing from apps/enrichment/pricing.py.
        Add new models by updating pricing.py, not this method (OCP).

        @param model: Model name (e.g., "google/gemini-2.5-pro")
        @param input_tokens: Number of input tokens
        @param output_tokens: Number of output tokens
        @param images: Number of input images
        @return: Cost in USD
        @raises CostCalculationError: If calculation fails
        """
        try:
            pricing = get_model_pricing(model)

            input_cost = (input_tokens / 1_000_000) * pricing["input_price_per_million"]
            output_cost = (output_tokens / 1_000_000) * pricing["output_price_per_million"]

            image_cost = 0.0
            if images > 0 and pricing["image_price_per_thousand"] > 0:
                image_cost = (images / 1_000) * pricing["image_price_per_thousand"]

            total_cost = input_cost + output_cost + image_cost

            logger.debug(
                f"OpenRouter cost: {model}, "
                f"input={input_tokens}tok(${input_cost:.6f}), "
                f"output={output_tokens}tok(${output_cost:.6f}), "
                f"images={images}(${image_cost:.6f}), "
                f"total=${total_cost:.6f}"
            )

            return total_cost

        except Exception as e:
            raise CostCalculationError(f"Failed to calculate OpenRouter cost: {e}") from e

    @staticmethod
    def calculate_google_places_cost(
        operation: str = "text_search",
        requests: int = 1,
        monthly_usage: int = 0,
    ) -> float:
        """
        Calculate cost for Google Places API calls using tiered pricing.

        Uses externalized pricing from apps/enrichment/pricing.py.

        @param operation: Type of operation
        @param requests: Number of requests made
        @param monthly_usage: Current monthly usage for tiered pricing
        @return: Cost in USD
        """
        try:
            pricing_info = get_places_operation_pricing(operation)

            total_monthly_usage = monthly_usage + requests

            # Data-driven tier lookup (OCP - add tiers to GOOGLE_PLACES_PRICING_TIERS)
            tier_key = GOOGLE_PLACES_DEFAULT_TIER_KEY
            for threshold, key in GOOGLE_PLACES_PRICING_TIERS:
                if total_monthly_usage <= threshold:
                    tier_key = key
                    break

            cost_per_1000 = pricing_info["cost_per_1000"][tier_key]

            total_cost = (requests / 1000) * cost_per_1000

            logger.debug(
                f"Google Places cost: {operation}, "
                f"requests={requests}, tier_rate=${cost_per_1000}/1k, cost=${total_cost:.6f}"
            )

            return total_cost

        except Exception as e:
            raise CostCalculationError(f"Failed to calculate Google Places cost: {e}") from e

    @staticmethod
    def calculate_spotify_cost(
        operation: str = "search",  # noqa: ARG004
        requests: int = 1,
        hourly_usage: int = 0,
        *,
        use_extended_quota: bool = False,
    ) -> float:
        """
        Calculate cost for Spotify Web API calls.

        @param operation: Type of operation
        @param requests: Number of requests made
        @param hourly_usage: Current hourly usage
        @param use_extended_quota: Whether to use extended quota pricing
        @return: Cost in USD (typically $0.00 for free tier)
        """
        try:
            if requests <= 0:
                return 0.0

            if not use_extended_quota:
                return 0.0

            pricing = SPOTIFY_PRICING["extended_quota"]

            if hourly_usage + requests <= pricing["quota_threshold"]:
                return 0.0

            excess_requests = max(0, (hourly_usage + requests) - pricing["quota_threshold"])
            cost_per_request = pricing["cost_per_1000"] / 1000
            total_cost = excess_requests * cost_per_request

            logger.debug(
                f"Spotify cost: {requests} requests, {excess_requests} excess, ${total_cost:.6f}"
            )

            return total_cost

        except Exception as e:
            raise CostCalculationError(f"Failed to calculate Spotify cost: {e}") from e

    @staticmethod
    def calculate_photon_cost(
        operation: str = "search",  # noqa: ARG004
        requests: int = 1,
    ) -> float:
        """
        Calculate cost for Photon geocoder calls.

        Photon is self-hosted; cost is treated as $0.00 per request.

        @param operation: Operation type (unused)
        @param requests: Number of requests made
        @return: Cost in USD (always 0.0)
        """
        if requests <= 0:
            return 0.0
        return 0.0

    @staticmethod
    def calculate_firecrawl_cost(
        operation_type: str = "scrape",
        pages: int = 1,
        *,
        has_pdf: bool = False,
        pdf_pages: int = 0,
        stealth_mode: bool = False,
    ) -> float:
        """
        Calculate Firecrawl API cost.

        Uses strategy pattern via FIRECRAWL_OPERATION_CALCULATORS registry.
        To add new operation types, create a new FirecrawlOperationCalculator
        subclass and register it - no modification to this method needed (OCP).

        @param operation_type: Type of operation ("scrape", "extract", "search")
        @param pages: Number of pages scraped
        @param has_pdf: Whether PDF parsing was used
        @param pdf_pages: Number of PDF pages
        @param stealth_mode: Whether stealth proxy mode was used
        @return: Cost in USD
        """
        if operation_type not in FIRECRAWL_PRICING:
            logger.warning(f"Unknown Firecrawl operation: {operation_type}, using default")
            return FIRECRAWL_DEFAULT_COST

        pricing = FIRECRAWL_PRICING[operation_type]

        # Use registered calculator (OCP - extend by adding new calculators)
        calculator = FIRECRAWL_OPERATION_CALCULATORS.get(operation_type)
        if calculator is None:
            logger.warning(f"No calculator for operation: {operation_type}, using default")
            return FIRECRAWL_DEFAULT_COST

        cost = calculator.calculate(
            pricing,
            pages,
            has_pdf=has_pdf,
            pdf_pages=pdf_pages,
            stealth_mode=stealth_mode,
        )

        return round(cost, 6)


# =============================================================================
# CostRepository Protocol - DIP: Depend on abstraction
# =============================================================================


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


# =============================================================================
# CostRepository - Database Persistence (SRP: Only DB operations)
# =============================================================================


class CostRepository:
    """
    Handles database persistence for cost data.

    Single Responsibility: Only database operations, no calculation or tracking logic.
    """

    # Provider enum to database string mapping
    PROVIDER_MAP = {
        APIProvider.OPENROUTER: "openrouter",
        APIProvider.GOOGLE_PLACES: "google_places",
        APIProvider.PHOTON: "photon",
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
        """
        Save API calls to api_call_metrics table.

        @param calls: List of API calls to save
        @param poster_id: Poster UUID
        @param run_id: Run UUID
        @param stage: Stage name
        @param conn: Database connection
        """
        insert_query = """
            INSERT INTO api_call_metrics (
                poster_id, run_id, stage, provider, model, operation,
                tokens_input, tokens_output, queries_count, cost_usd,
                metadata, duration_ms, success, error_message
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
        """

        for call in calls:
            provider_str = self.PROVIDER_MAP.get(call.provider, call.provider.value)
            await conn.execute(
                insert_query,
                poster_id,
                run_id,
                stage,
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
        """
        Update or insert poster cost aggregates.

        @param poster_id: Poster UUID
        @param run_id: Run UUID
        @param totals: Aggregated cost totals
        @param conn: Database connection
        """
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


# =============================================================================
# CostTracker - In-Memory Tracking (SRP: Only in-memory tracking)
# =============================================================================


class CostTracker:
    """
    Thread-safe in-memory cost tracker.

    Single Responsibility: Track API calls in memory, delegate DB to repository.
    Uses composition for cost calculation and DB persistence.
    """

    def __init__(
        self,
        max_history: int = 1000,
        repository: CostRepository | None = None,
    ) -> None:
        """
        Initialize cost tracker.

        @param max_history: Maximum number of API calls to keep in history
        @param repository: Optional repository for DB persistence (DIP)
        """
        self._lock = threading.Lock()
        self._api_calls: list[APICall] = []
        self._max_history = max_history
        self._start_time = datetime.now()
        self._repository = repository or CostRepository()

        self._session_costs: dict[APIProvider, float] = dict.fromkeys(APIProvider, 0.0)
        self._session_calls: dict[APIProvider, int] = dict.fromkeys(APIProvider, 0)

        logger.info(f"Cost tracker initialized with max history: {max_history}")

    # Delegate cost calculations to CostCalculator (backwards compatibility)
    def calculate_openrouter_cost(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
        images: int = 0,
    ) -> float:
        """Calculate OpenRouter cost (delegates to CostCalculator)."""
        return CostCalculator.calculate_openrouter_cost(model, input_tokens, output_tokens, images)

    def calculate_google_places_cost(
        self,
        operation: str = "text_search",
        requests: int = 1,
        monthly_usage: int = 0,
    ) -> float:
        """Calculate Google Places cost (delegates to CostCalculator)."""
        return CostCalculator.calculate_google_places_cost(operation, requests, monthly_usage)

    def calculate_spotify_cost(
        self,
        operation: str = "search",
        requests: int = 1,
        hourly_usage: int = 0,
        *,
        use_extended_quota: bool = False,
    ) -> float:
        """Calculate Spotify cost (delegates to CostCalculator)."""
        return CostCalculator.calculate_spotify_cost(
            operation, requests, hourly_usage, use_extended_quota=use_extended_quota
        )

    def calculate_photon_cost(
        self,
        operation: str = "search",
        requests: int = 1,
    ) -> float:
        """Calculate Photon cost (delegates to CostCalculator)."""
        return CostCalculator.calculate_photon_cost(operation, requests)

    def calculate_firecrawl_cost(
        self,
        operation_type: str = "scrape",
        pages: int = 1,
        *,
        has_pdf: bool = False,
        pdf_pages: int = 0,
        stealth_mode: bool = False,
    ) -> float:
        """Calculate Firecrawl cost (delegates to CostCalculator)."""
        return CostCalculator.calculate_firecrawl_cost(
            operation_type, pages, has_pdf=has_pdf, pdf_pages=pdf_pages, stealth_mode=stealth_mode
        )

    def track_api_call(
        self,
        provider: APIProvider,
        cost: float,
        metadata: dict[str, Any] | None = None,
        duration_ms: float = 0.0,
        *,
        success: bool = True,
        error_message: str | None = None,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> None:
        """
        Track an API call with its cost and metadata.

        @param provider: API provider
        @param cost: Cost of the API call in USD
        @param metadata: Additional metadata about the call
        @param duration_ms: Duration of the call in milliseconds
        @param success: Whether the call was successful
        @param error_message: Error message if call failed
        @param poster_id: Optional poster ID for per-poster tracking
        @param run_id: Optional run ID for grouping calls
        @param stage: Optional stage name
        """
        with self._lock:
            api_call = APICall(
                provider=provider,
                timestamp=datetime.now(),
                cost=cost,
                metadata=metadata or {},
                duration_ms=duration_ms,
                success=success,
                error_message=error_message,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

            self._api_calls.append(api_call)

            if len(self._api_calls) > self._max_history:
                self._api_calls = self._api_calls[-self._max_history :]

            self._session_costs[provider] += cost
            self._session_calls[provider] += 1

            logger.info(
                f"API call tracked: {provider.value}, "
                f"cost=${cost:.6f}, success={success}, "
                f"duration={duration_ms:.1f}ms"
            )

    def snapshot_by_context(
        self,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> tuple[list[APICall], dict[str, Any]]:
        """
        Get API calls filtered by context and return aggregated totals.

        @param poster_id: Filter by poster ID
        @param run_id: Filter by run ID
        @param stage: Filter by stage
        @return: Tuple of (filtered calls list, aggregated totals dict)
        """
        with self._lock:
            filtered_calls = self._api_calls

            if poster_id:
                filtered_calls = [c for c in filtered_calls if c.poster_id == poster_id]
            if run_id:
                filtered_calls = [c for c in filtered_calls if c.run_id == run_id]
            if stage:
                filtered_calls = [c for c in filtered_calls if c.stage == stage]

            totals: dict[str, Any] = {
                "total_cost": sum(c.cost for c in filtered_calls),
                "total_calls": len(filtered_calls),
                "costs_by_provider": {},
                "calls_by_provider": {},
                "tokens_input_total": 0,
                "tokens_output_total": 0,
                "queries_total": 0,
            }

            for call in filtered_calls:
                provider_key = call.provider.value
                totals["costs_by_provider"][provider_key] = (
                    totals["costs_by_provider"].get(provider_key, 0.0) + call.cost
                )
                totals["calls_by_provider"][provider_key] = (
                    totals["calls_by_provider"].get(provider_key, 0) + 1
                )

                totals["tokens_input_total"] += call.metadata.get("input_tokens", 0)
                totals["tokens_output_total"] += call.metadata.get("output_tokens", 0)
                totals["queries_total"] += call.metadata.get("queries", 0)

            return filtered_calls, totals

    async def flush_to_db(
        self,
        poster_id: str,
        run_id: str,
        stage: str,
        conn: Any,
    ) -> None:
        """
        Persist tracked API calls to database.

        Delegates to CostRepository for actual DB operations.

        @param poster_id: Poster UUID
        @param run_id: Run UUID
        @param stage: Stage name
        @param conn: Database connection
        """
        calls, totals = self.snapshot_by_context(poster_id=poster_id, run_id=run_id, stage=stage)

        if not calls:
            logger.debug(
                f"No API calls to flush for poster_id={poster_id}, run_id={run_id}, stage={stage}"
            )
            return

        logger.info(
            f"Flushing {len(calls)} API calls to DB for poster_id={poster_id}, stage={stage}"
        )

        await self._repository.save_api_calls(calls, poster_id, run_id, stage, conn)
        await self._repository.update_poster_costs(poster_id, run_id, totals, conn)

        logger.info(
            f"Flushed costs to DB: poster_id={poster_id}, "
            f"total=${totals['total_cost']:.6f}, "
            f"calls={totals['total_calls']}"
        )


# =============================================================================
# Global Cost Tracker Instance
# =============================================================================

_global_cost_tracker: CostTracker | None = None
_tracker_lock = threading.Lock()


def get_global_cost_tracker() -> CostTracker:
    """Get or create global cost tracker instance (thread-safe singleton)."""
    global _global_cost_tracker

    if _global_cost_tracker is None:
        with _tracker_lock:
            if _global_cost_tracker is None:
                _global_cost_tracker = CostTracker()

    return _global_cost_tracker
