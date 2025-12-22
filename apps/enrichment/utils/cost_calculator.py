"""
Cost Calculator Utility - API Usage Cost Tracking and Calculation

Purpose:
    Comprehensive cost tracking utility for all API providers used in the enrichment
    pipeline. Provides real-time cost calculation, usage monitoring, and budget
    management across OpenRouter, Tavily, Google KG, Google Places, and Spotify APIs.

Critical Components:
    - CostTracker: Main class for tracking costs across all API providers
    - APIProvider: Enum defining supported API providers with pricing models
    - Cost calculation methods for each provider with current pricing
    - Usage aggregation and reporting functionality
    - Thread-safe cost accumulation for concurrent API calls

Navigation Guide:
    1. Start with CostTracker for main functionality
    2. Provider-specific cost calculation in calculate_*_cost() methods
    3. Usage tracking in track_api_call() method
    4. Cost reporting in get_cost_summary() and get_detailed_costs()
    5. Integration decorators for seamless API call interception

Design Decisions:
    - Real-time cost calculation based on actual usage metrics
    - Provider-specific pricing models with current rates (Sept 2025)
    - Thread-safe implementation for concurrent API calls
    - Detailed cost breakdown for transparency and optimization
    - Memory-efficient tracking with configurable retention
    - Atomic operations with clear error handling

Dependencies:
    - Used by: All API provider classes (OpenRouter, Tavily, Google KG/Places, Spotify)
    - Depends on: threading, datetime, logging, typing
    - External: None (standalone utility)

Example Usage:
    from apps.enrichment.utils.cost_calculator import CostTracker, APIProvider

    tracker = CostTracker()
    cost = tracker.calculate_openrouter_cost(
        model="google/gemini-2.5-pro",
        input_tokens=1000,
        output_tokens=500
    )
    tracker.track_api_call(APIProvider.OPENROUTER, cost, {"model": "gemini-2.5-pro"})

Performance Notes:
    - Cost calculation: <1ms per call
    - Memory usage: ~1KB per tracked API call
    - Thread-safe operations with minimal locking overhead
    - Configurable cost history retention (default: 1000 calls)
"""

import json
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Optional

from apps.shared.constants import (
    EXA_NEURAL_RESULTS_THRESHOLD,
    GOOGLE_PLACES_TIER_1M,
    GOOGLE_PLACES_TIER_5M,
    GOOGLE_PLACES_TIER_100K,
    GOOGLE_PLACES_TIER_500K,
    TUPLE_MIN_LENGTH,
)

# Configure logging
logger = logging.getLogger(__name__)


# API Pricing Constants (as of September 2025)
class APIProvider(Enum):
    """Supported API providers with their identifiers."""

    OPENROUTER = "openrouter"
    TAVILY = "tavily"
    GOOGLE_KG = "google_kg"
    GOOGLE_CSE = "google_cse"
    GOOGLE_PLACES = "google_places"
    WIKIPEDIA = "wikipedia"
    SPOTIFY = "spotify"
    FIRECRAWL = "firecrawl"
    EXA = "exa"


# OpenRouter Pricing (per million tokens)
OPENROUTER_PRICING = {
    "google/gemini-2.5-pro": {
        "input_price_per_million": 1.25,  # $1.25/M input tokens
        "output_price_per_million": 10.0,  # $10/M output tokens
        "image_price_per_thousand": 5.16,  # $5.16/K input images
        "context_limit": 1_048_576,
    },
    "google/gemini-2.5-flash-lite": {
        "input_price_per_million": 0.10,  # $0.10/M input tokens
        "output_price_per_million": 0.40,  # $0.40/M output tokens
        "image_price_per_thousand": 0.0,  # No image pricing listed
        "context_limit": 1_048_576,
    },
    "google/gemini-2.5-flash-lite-preview-09-2025": {
        "input_price_per_million": 0.10,  # $0.10/M input tokens
        "output_price_per_million": 0.40,  # $0.40/M output tokens
        "image_price_per_thousand": 0.0,  # No image pricing listed
        "context_limit": 1_048_576,
    },
    # Add more models as needed
    "default": {
        "input_price_per_million": 1.0,
        "output_price_per_million": 3.0,
        "image_price_per_thousand": 2.0,
        "context_limit": 128_000,
    },
}

# Tavily Pricing (per credit) - Updated with correct pricing
TAVILY_PRICING = {
    "researcher_plan": {
        "credits_per_month": 1000,
        "monthly_cost": 0.0,  # Free plan but credits have value
        "cost_per_credit": 0.008,  # Use pay-as-you-go rate as baseline value
        "search_basic_credits": 1,
        "search_advanced_credits": 2,
        "extract_basic_credits_per_5_urls": 1,
        "extract_advanced_credits_per_5_urls": 2,
        "map_credits_per_10_pages": 1,
        "map_with_instructions_credits_per_10_pages": 2,
    },
    "project_plan": {
        "credits_per_month": 4000,
        "monthly_cost": 30.0,
        "cost_per_credit": 0.0075,
        "search_basic_credits": 1,
        "search_advanced_credits": 2,
        "extract_basic_credits_per_5_urls": 1,
        "extract_advanced_credits_per_5_urls": 2,
        "map_credits_per_10_pages": 1,
        "map_with_instructions_credits_per_10_pages": 2,
    },
    "bootstrap_plan": {
        "credits_per_month": 15000,
        "monthly_cost": 100.0,
        "cost_per_credit": 0.0067,
        "search_basic_credits": 1,
        "search_advanced_credits": 2,
        "extract_basic_credits_per_5_urls": 1,
        "extract_advanced_credits_per_5_urls": 2,
        "map_credits_per_10_pages": 1,
        "map_with_instructions_credits_per_10_pages": 2,
    },
    "startup_plan": {
        "credits_per_month": 38000,
        "monthly_cost": 220.0,
        "cost_per_credit": 0.0058,
        "search_basic_credits": 1,
        "search_advanced_credits": 2,
        "extract_basic_credits_per_5_urls": 1,
        "extract_advanced_credits_per_5_urls": 2,
        "map_credits_per_10_pages": 1,
        "map_with_instructions_credits_per_10_pages": 2,
    },
    "growth_plan": {
        "credits_per_month": 100000,
        "monthly_cost": 500.0,
        "cost_per_credit": 0.005,
        "search_basic_credits": 1,
        "search_advanced_credits": 2,
        "extract_basic_credits_per_5_urls": 1,
        "extract_advanced_credits_per_5_urls": 2,
        "map_credits_per_10_pages": 1,
        "map_with_instructions_credits_per_10_pages": 2,
    },
    "pay_as_you_go": {
        "credits_per_month": 0,  # No monthly limit
        "monthly_cost": 0.0,
        "cost_per_credit": 0.008,
        "search_basic_credits": 1,
        "search_advanced_credits": 2,
        "extract_basic_credits_per_5_urls": 1,
        "extract_advanced_credits_per_5_urls": 2,
        "map_credits_per_10_pages": 1,
        "map_with_instructions_credits_per_10_pages": 2,
    },
}

# Google Knowledge Graph Pricing - Updated with official pricing
GOOGLE_KG_PRICING = {
    "free_quota_per_day": 100_000,  # 100k read calls per day at no charge
    "cost_per_call": 0.0,  # Actually free within daily quota (100k calls/day)
    "quota_exceeded_cost_per_call": 0.005,  # Estimated cost if quota exceeded (not officially documented)
}

# Google Custom Search API Pricing - Official pricing from developers.google.com
GOOGLE_CSE_PRICING = {
    "free_tier": {
        "queries_per_day": 100,  # 100 search queries per day for free
        "cost_per_query": 0.0,
    },
    "paid_tier": {
        "cost_per_1000_queries": 5.0,  # $5 per 1000 queries after free tier
        "cost_per_query": 0.005,  # $0.005 per query
        "max_queries_per_day": 10_000,  # Up to 10k queries per day maximum
    },
}

# Google Places Pricing - Updated with official pricing from Sept 2025
GOOGLE_PLACES_PRICING = {
    # Places API (New) - Pro tier pricing
    "text_search_pro": {
        "free_cap": 5000,
        "cost_per_1000": {
            "0_to_100k": 32.00,  # $32.00 per 1000 requests (5k-100k)
            "100k_to_500k": 25.60,  # $25.60 per 1000 requests (100k-500k)
            "500k_to_1m": 19.20,  # $19.20 per 1000 requests (500k-1M)
            "1m_to_5m": 9.60,  # $9.60 per 1000 requests (1M-5M)
            "5m_plus": 2.40,  # $2.40 per 1000 requests (5M+)
        },
    },
    "nearby_search_pro": {
        "free_cap": 5000,
        "cost_per_1000": {
            "0_to_100k": 32.00,  # $32.00 per 1000 requests
            "100k_to_500k": 25.60,  # $25.60 per 1000 requests
            "500k_to_1m": 19.20,  # $19.20 per 1000 requests
            "1m_to_5m": 9.60,  # $9.60 per 1000 requests
            "5m_plus": 2.40,  # $2.40 per 1000 requests
        },
    },
    "place_details_pro": {
        "free_cap": 5000,
        "cost_per_1000": {
            "0_to_100k": 17.00,  # $17.00 per 1000 requests
            "100k_to_500k": 13.60,  # $13.60 per 1000 requests
            "500k_to_1m": 10.20,  # $10.20 per 1000 requests
            "1m_to_5m": 5.10,  # $5.10 per 1000 requests
            "5m_plus": 1.28,  # $1.28 per 1000 requests
        },
    },
    # Default to text_search_pro pricing for our use case
    "default_operation": "text_search_pro",
}

# Spotify Web API Pricing - Updated with official pricing from Sept 2025
SPOTIFY_PRICING = {
    # Spotify Web API is free for most use cases with rate limits
    "free_tier": {
        "cost_per_request": 0.0,  # Free for most endpoints
        "rate_limits": {
            "default": 100,  # 100 requests per minute per endpoint
            "search": 100,  # 100 requests per minute
            "artist": 100,  # 100 requests per minute
            "albums": 100,  # 100 requests per minute
            "tracks": 100,  # 100 requests per minute
        },
    },
    # Extended Quota Service (for high-volume applications)
    "extended_quota": {
        "cost_per_1000": 0.50,  # Estimated $0.50 per 1000 requests above quota
        "quota_threshold": 10000,  # Requests per hour before extended quota applies
    },
    # Default operation cost (free tier)
    "default_cost_per_request": 0.0,
}

# Exa.ai Pricing - Official pricing from exa.ai/pricing
EXA_PRICING = {
    "neural_search": {
        "1_to_25_results": 0.005,  # $5/1000 requests
        "26_to_100_results": 0.025,  # $25/1000 requests
    },
    "keyword_search": 0.0025,  # $2.50/1000 requests
    "content_text_per_page": 0.001,  # $1/1000 pages
    "content_highlight_per_page": 0.001,  # $1/1000 pages
    "content_summary_per_page": 0.001,  # $1/1000 pages
    "answer_per_request": 0.005,  # $5/1000 answers
}


@dataclass
class APICall:
    """Represents a single API call with cost and metadata."""

    provider: APIProvider
    timestamp: datetime
    cost: float
    metadata: dict[str, Any] = field(default_factory=dict)
    duration_ms: float = 0.0
    success: bool = True
    error_message: Optional[str] = None
    # Context fields for per-poster tracking
    poster_id: Optional[str] = None
    run_id: Optional[str] = None
    stage: Optional[str] = None


@dataclass
class CostSummary:
    """Summary of costs across all providers."""

    total_cost: float
    costs_by_provider: dict[APIProvider, float]
    call_count: int
    calls_by_provider: dict[APIProvider, int]
    time_period: timedelta
    last_updated: datetime
    # New: Model-level breakdown for detailed analysis
    costs_by_model: dict[str, float] = field(default_factory=dict)
    calls_by_model: dict[str, int] = field(default_factory=dict)
    tokens_by_model: dict[str, dict[str, int]] = field(default_factory=dict)


class CostCalculationError(Exception):
    """Raised when cost calculation fails."""

    pass


class CostTracker:
    """
    Thread-safe cost tracker for all API providers.

    Tracks usage, calculates costs in real-time, and provides detailed reporting
    for budget management and optimization.
    """

    def __init__(self, max_history: int = 1000):
        """
        Initialize cost tracker.

        @param max_history: Maximum number of API calls to keep in history
        @type max_history: int
        """
        self._lock = threading.Lock()
        self._api_calls: list[APICall] = []
        self._max_history = max_history
        self._start_time = datetime.now()

        # Current session totals (thread-safe)
        self._session_costs: dict[APIProvider, float] = dict.fromkeys(APIProvider, 0.0)
        self._session_calls: dict[APIProvider, int] = dict.fromkeys(APIProvider, 0)

        logger.info(f"Cost tracker initialized with max history: {max_history}")

    def calculate_firecrawl_cost(
        self,
        operation_type: str = "scrape",
        pages: int = 1,
        *,
        has_pdf: bool = False,
        pdf_pages: int = 0,
        stealth_mode: bool = False,
    ) -> float:
        """
        Calculate Firecrawl API cost based on operation type and parameters.

        @param operation_type: Type of operation ("scrape", "extract", "search")
        @type operation_type: str
        @param pages: Number of pages scraped
        @type pages: int
        @param has_pdf: Whether PDF parsing was used
        @type has_pdf: bool
        @param pdf_pages: Number of PDF pages if PDF parsing was used
        @type pdf_pages: int
        @param stealth_mode: Whether stealth proxy mode was used
        @type stealth_mode: bool
        @return: Cost in USD
        @rtype: float
        """
        # Base pricing per operation type (estimates based on typical Firecrawl pricing)
        pricing = {
            "scrape": {
                "base_cost": 0.005,  # $0.005 per scrape
                "pdf_page_cost": 0.001,  # $0.001 per PDF page
                "stealth_multiplier": 4.0,  # 4x cost for stealth mode
            },
            "extract": {
                "base_cost_per_token": 0.000002,  # ~$2 per million tokens (rough estimate)
                "output_multiplier": 1.5,  # Output tokens cost more
            },
            "search": {
                "base_cost": 0.001,  # $0.001 per search result
                "stealth_multiplier": 4.0,  # 4x cost for stealth mode
            },
        }

        if operation_type not in pricing:
            logger.warning(
                f"Unknown Firecrawl operation type: {operation_type}, using default cost"
            )
            return 0.005  # Default fallback cost

        op_pricing = pricing[operation_type]

        if operation_type == "scrape":
            cost = op_pricing["base_cost"] * pages
            if has_pdf:
                cost += op_pricing["pdf_page_cost"] * pdf_pages
            if stealth_mode:
                cost *= op_pricing["stealth_multiplier"]

        elif operation_type == "extract":
            # Extract uses token-based pricing - this is a rough estimate
            # In practice, this should be calculated based on actual token usage
            cost = op_pricing["base_cost_per_token"] * 1000  # Rough estimate for typical extract

        elif operation_type == "search":
            cost = op_pricing["base_cost"] * pages
            if stealth_mode:
                cost *= op_pricing["stealth_multiplier"]

        return round(cost, 6)  # Round to 6 decimal places for precision

    def calculate_openrouter_cost(
        self, model: str, input_tokens: int, output_tokens: int, images: int = 0
    ) -> float:
        """
        Calculate cost for OpenRouter API call.

        @param model: Model name (e.g., "google/gemini-2.5-pro")
        @param input_tokens: Number of input tokens
        @param output_tokens: Number of output tokens
        @param images: Number of input images
        @return: Cost in USD
        @raises: CostCalculationError if model pricing not found
        """
        try:
            # Get pricing for model or use default
            pricing = OPENROUTER_PRICING.get(model, OPENROUTER_PRICING["default"])

            # Calculate token costs
            input_cost = (input_tokens / 1_000_000) * pricing["input_price_per_million"]
            output_cost = (output_tokens / 1_000_000) * pricing["output_price_per_million"]

            # Calculate image cost
            image_cost = 0.0
            if images > 0 and pricing["image_price_per_thousand"] > 0:
                image_cost = (images / 1_000) * pricing["image_price_per_thousand"]

            total_cost = input_cost + output_cost + image_cost

            logger.debug(
                f"OpenRouter cost calculated: {model}, "
                f"input={input_tokens}tok(${input_cost:.6f}), "
                f"output={output_tokens}tok(${output_cost:.6f}), "
                f"images={images}(${image_cost:.6f}), "
                f"total=${total_cost:.6f}"
            )

            return total_cost

        except Exception as e:
            raise CostCalculationError(f"Failed to calculate OpenRouter cost: {e}") from e

    def calculate_tavily_cost(
        self,
        operation: str,
        search_depth: str = "basic",
        url_count: int = 0,
        page_count: int = 0,
        *,
        has_instructions: bool = False,
        plan: str = "researcher_plan",
    ) -> float:
        """
        Calculate cost for Tavily API call.

        @param operation: Type of operation ("search", "extract", "crawl", "map")
        @param search_depth: Search depth ("basic" or "advanced")
        @param url_count: Number of URLs for extract operations
        @param page_count: Number of pages for map/crawl operations
        @param has_instructions: Whether instructions were provided
        @param plan: Tavily plan ("researcher_plan", "project_plan")
        @return: Cost in USD
        """
        try:
            pricing = TAVILY_PRICING.get(plan, TAVILY_PRICING["researcher_plan"])
            cost_per_credit = pricing["cost_per_credit"]
            credits_used = 0

            if operation == "search":
                if search_depth == "advanced":
                    credits_used = pricing["search_advanced_credits"]
                else:
                    credits_used = pricing["search_basic_credits"]

            elif operation == "extract":
                # Every 5 successful URL extractions cost credits
                credit_blocks = max(1, (url_count + 4) // 5)  # Round up
                if search_depth == "advanced":
                    credits_used = credit_blocks * pricing["extract_advanced_credits_per_5_urls"]
                else:
                    credits_used = credit_blocks * pricing["extract_basic_credits_per_5_urls"]

            elif operation in ["map", "crawl"]:
                # Every 10 pages cost credits
                credit_blocks = max(1, (page_count + 9) // 10)  # Round up
                if has_instructions:
                    credits_used = (
                        credit_blocks * pricing["map_with_instructions_credits_per_10_pages"]
                    )
                else:
                    credits_used = credit_blocks * pricing["map_credits_per_10_pages"]

                # For crawl, add extraction cost
                if operation == "crawl":
                    extract_blocks = max(1, (page_count + 4) // 5)
                    if search_depth == "advanced":
                        credits_used += (
                            extract_blocks * pricing["extract_advanced_credits_per_5_urls"]
                        )
                    else:
                        credits_used += extract_blocks * pricing["extract_basic_credits_per_5_urls"]

            total_cost = credits_used * cost_per_credit

            logger.debug(
                f"Tavily cost calculated: {operation}({search_depth}), "
                f"urls={url_count}, pages={page_count}, "
                f"credits={credits_used}, cost=${total_cost:.6f}"
            )

            return total_cost

        except Exception as e:
            raise CostCalculationError(f"Failed to calculate Tavily cost: {e}") from e

    def calculate_google_kg_cost(self, queries: int = 1) -> float:
        """
        Calculate cost for Google Knowledge Graph API calls.

        NOTE: For realistic cost estimates, we assume queries exceed the free quota and use
        the paid rate. This provides more accurate cost projections for production usage.

        @param queries: Number of queries made
        @return: Cost in USD
        """
        # For realistic cost estimates, assume we exceed free quota and charge paid rate
        cost = queries * GOOGLE_KG_PRICING["quota_exceeded_cost_per_call"]

        logger.debug(
            f"Google KG cost calculated: {queries} queries, "
            f"cost=${cost:.6f} (paid tier rate, ignoring free quota)"
        )
        return cost

    def calculate_google_cse_cost(self, queries: int = 1, daily_usage: int = 0) -> float:
        """
        Calculate cost for Google Custom Search API calls using official pricing.

        NOTE: For realistic cost estimates, we assume all queries are charged at paid tier rates,
        ignoring free tier quotas. This provides more accurate cost projections for production usage.

        Based on official pricing from developers.google.com/custom-search/v1/overview:
        - Paid tier: $5 per 1000 queries ($0.005 per query)
        - Up to 10k queries per day maximum

        @param queries: Number of queries to make
        @type queries: int
        @param daily_usage: Current daily usage (for limit checking only, not for free tier calculation)
        @type daily_usage: int
        @return: Cost in USD
        @rtype: float
        @raises: CostCalculationError if exceeding daily limits
        """
        try:
            if queries <= 0:
                return 0.0

            # Check daily limits
            total_daily_queries = daily_usage + queries
            max_daily = GOOGLE_CSE_PRICING["paid_tier"]["max_queries_per_day"]

            if total_daily_queries > max_daily:
                raise CostCalculationError(
                    f"Google Custom Search daily limit exceeded: {total_daily_queries} > {max_daily}"
                )

            # Always charge paid tier rate for realistic cost estimates
            cost_per_query = GOOGLE_CSE_PRICING["paid_tier"]["cost_per_query"]
            total_cost = queries * cost_per_query

            logger.debug(
                f"Google CSE cost calculated: {queries} queries, "
                f"cost=${total_cost:.6f} (paid tier rate, ignoring free quota)"
            )

            return total_cost

        except Exception as e:
            raise CostCalculationError(f"Failed to calculate Google Custom Search cost: {e}") from e

    def calculate_google_places_cost(
        self, operation: str = "text_search", requests: int = 1, monthly_usage: int = 0
    ) -> float:
        """
        Calculate cost for Google Places API calls using tiered pricing.

        NOTE: For realistic cost estimates, we assume all requests are charged at paid tier rates,
        ignoring free tier caps. This provides more accurate cost projections for production usage.

        @param operation: Type of operation ("text_search", "nearby_search", "place_details")
        @param requests: Number of requests made
        @param monthly_usage: Current monthly usage (for tiered pricing calculation only)
        @return: Cost in USD
        """
        try:
            # Map operations to pricing tiers
            operation_map = {
                "text_search": "text_search_pro",
                "nearby_search": "nearby_search_pro",
                "place_details": "place_details_pro",
                "find_place": "text_search_pro",  # Map legacy to new API
            }

            pricing_key = operation_map.get(operation, GOOGLE_PLACES_PRICING["default_operation"])
            pricing_info = GOOGLE_PLACES_PRICING[pricing_key]

            # Calculate cost based on tiered pricing
            # Determine which tier we're in based on total monthly usage
            total_monthly_usage = monthly_usage + requests

            if total_monthly_usage <= GOOGLE_PLACES_TIER_100K:
                cost_per_1000 = pricing_info["cost_per_1000"]["0_to_100k"]
            elif total_monthly_usage <= GOOGLE_PLACES_TIER_500K:
                cost_per_1000 = pricing_info["cost_per_1000"]["100k_to_500k"]
            elif total_monthly_usage <= GOOGLE_PLACES_TIER_1M:
                cost_per_1000 = pricing_info["cost_per_1000"]["500k_to_1m"]
            elif total_monthly_usage <= GOOGLE_PLACES_TIER_5M:
                cost_per_1000 = pricing_info["cost_per_1000"]["1m_to_5m"]
            else:
                cost_per_1000 = pricing_info["cost_per_1000"]["5m_plus"]

            # Always charge all requests at the appropriate tier rate (ignoring free cap)
            total_cost = (requests / 1000) * cost_per_1000

            logger.debug(
                f"Google Places cost calculated: {operation}, "
                f"requests={requests}, monthly_usage={monthly_usage}, "
                f"tier_rate=${cost_per_1000}/1k, cost=${total_cost:.6f} (paid tier rate, ignoring free cap)"
            )

            return total_cost

        except Exception as e:
            raise CostCalculationError(f"Failed to calculate Google Places cost: {e}") from e

    def calculate_spotify_cost(
        self,
        operation: str = "search",  # noqa: ARG002
        requests: int = 1,
        hourly_usage: int = 0,
        *,
        use_extended_quota: bool = False,
    ) -> float:
        """
        Calculate cost for Spotify Web API calls.

        Most Spotify Web API endpoints are free with rate limits.
        Extended Quota Service may apply for high-volume applications.

        @param operation: Type of operation ("search", "artist", "albums", "tracks", "artist_details")
        @param requests: Number of requests made
        @param hourly_usage: Current hourly usage (for quota calculations)
        @param use_extended_quota: Whether to use extended quota pricing
        @return: Cost in USD (typically $0.00 for free tier)
        """
        try:
            if requests <= 0:
                return 0.0

            # Most Spotify API calls are free within rate limits
            if not use_extended_quota:
                return 0.0

            # Extended Quota Service pricing (for high-volume applications)
            pricing = SPOTIFY_PRICING["extended_quota"]

            # Check if usage exceeds free quota threshold
            if hourly_usage + requests <= pricing["quota_threshold"]:
                return 0.0

            # Calculate requests that exceed the free quota
            excess_requests = max(0, (hourly_usage + requests) - pricing["quota_threshold"])

            # Calculate cost for excess requests
            cost_per_request = pricing["cost_per_1000"] / 1000
            total_cost = excess_requests * cost_per_request

            logger.debug(
                f"Spotify cost calculation: {requests} requests, "
                f"{excess_requests} excess, ${total_cost:.6f}"
            )

            return total_cost

        except Exception as e:
            raise CostCalculationError(f"Failed to calculate Spotify cost: {e}") from e

    def calculate_exa_cost(
        self,
        search_type: str = "neural",
        num_results: int = 10,
        *,
        include_text: bool = False,
        include_highlight: bool = False,
        include_summary: bool = False,
        is_answer: bool = False,
    ) -> float:
        """
        Calculate cost for Exa.ai API call.

        @param search_type: "neural", "keyword", or "auto" (treated as neural)
        @param num_results: Number of results returned
        @param include_text: Whether full text was extracted
        @param include_highlight: Whether highlights were extracted
        @param include_summary: Whether summaries were generated
        @param is_answer: Whether this was an Answer API call
        @return: Cost in USD
        """
        try:
            cost = 0.0

            # Answer API is separate pricing
            if is_answer:
                return EXA_PRICING["answer_per_request"]

            # Search cost
            if search_type == "keyword":
                cost += EXA_PRICING["keyword_search"]
            elif num_results <= EXA_NEURAL_RESULTS_THRESHOLD:
                cost += EXA_PRICING["neural_search"]["1_to_25_results"]
            else:
                cost += EXA_PRICING["neural_search"]["26_to_100_results"]

            # Content costs (per page)
            if include_text:
                cost += num_results * EXA_PRICING["content_text_per_page"]
            if include_highlight:
                cost += num_results * EXA_PRICING["content_highlight_per_page"]
            if include_summary:
                cost += num_results * EXA_PRICING["content_summary_per_page"]

            logger.debug(
                f"Exa cost calculated: type={search_type}, "
                f"results={num_results}, text={include_text}, "
                f"summary={include_summary}, cost=${cost:.6f}"
            )

            return cost

        except Exception as e:
            raise CostCalculationError(f"Failed to calculate Exa cost: {e}") from e

    def calculate_wikipedia_cost(self, operation: str = "search", requests: int = 1) -> float:
        """
        Calculate cost for Wikipedia MediaWiki API calls.

        Wikipedia's MediaWiki API is completely free to use with reasonable usage.
        No API key required, no rate limits for normal usage.

        @param operation: Type of operation ("search", "extract_content", "entity_info", "geosearch")
        @param requests: Number of requests made
        @return: Cost in USD (always $0.00 for free API)
        @raises: CostCalculationError for calculation failures
        """
        try:
            # Wikipedia MediaWiki API is completely free
            total_cost = 0.00

            logger.debug(
                f"Wikipedia cost calculation: {operation}, "
                f"requests={requests}, cost=${total_cost:.6f} (free API)"
            )

            return total_cost

        except Exception as e:
            raise CostCalculationError(f"Failed to calculate Wikipedia cost: {e}") from e

    def track_api_call(
        self,
        provider: APIProvider,
        cost: float,
        metadata: dict[str, Any] = None,
        duration_ms: float = 0.0,
        *,
        success: bool = True,
        error_message: Optional[str] = None,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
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
        @param run_id: Optional run ID for grouping calls within a stage
        @param stage: Optional stage name (e.g., 'pre_enrichment', 'deep_enrichment')
        """
        with self._lock:
            # Create API call record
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

            # Add to history
            self._api_calls.append(api_call)

            # Maintain history size
            if len(self._api_calls) > self._max_history:
                self._api_calls = self._api_calls[-self._max_history :]

            # Update session totals
            self._session_costs[provider] += cost
            self._session_calls[provider] += 1

            logger.info(
                f"API call tracked: {provider.value}, "
                f"cost=${cost:.6f}, success={success}, "
                f"duration={duration_ms:.1f}ms"
            )

    def get_session_total_cost(self) -> float:
        """Get total cost for current session."""
        with self._lock:
            return sum(self._session_costs.values())

    def get_cost_summary(self, time_window: Optional[timedelta] = None) -> CostSummary:
        """
        Get comprehensive cost summary.

        @param time_window: Time window to analyze (None for entire session)
        @return: Cost summary with breakdown by provider and model
        """
        with self._lock:
            cutoff_time = None
            if time_window:
                cutoff_time = datetime.now() - time_window

            # Filter calls by time window
            relevant_calls = self._api_calls
            if cutoff_time:
                relevant_calls = [call for call in self._api_calls if call.timestamp >= cutoff_time]

            # Calculate totals
            total_cost = sum(call.cost for call in relevant_calls)
            costs_by_provider = dict.fromkeys(APIProvider, 0.0)
            calls_by_provider = dict.fromkeys(APIProvider, 0)

            # New: Model-level tracking
            costs_by_model = {}
            calls_by_model = {}
            tokens_by_model = {}

            for call in relevant_calls:
                costs_by_provider[call.provider] += call.cost
                calls_by_provider[call.provider] += 1

                # Track model-level data for OpenRouter calls
                if call.provider == APIProvider.OPENROUTER and "model" in call.metadata:
                    model = call.metadata["model"]
                    costs_by_model[model] = costs_by_model.get(model, 0.0) + call.cost
                    calls_by_model[model] = calls_by_model.get(model, 0) + 1

                    # Track token usage
                    if model not in tokens_by_model:
                        tokens_by_model[model] = {"input": 0, "output": 0}
                    tokens_by_model[model]["input"] += call.metadata.get("input_tokens", 0)
                    tokens_by_model[model]["output"] += call.metadata.get("output_tokens", 0)

            return CostSummary(
                total_cost=total_cost,
                costs_by_provider=costs_by_provider,
                call_count=len(relevant_calls),
                calls_by_provider=calls_by_provider,
                time_period=time_window or (datetime.now() - self._start_time),
                last_updated=datetime.now(),
                costs_by_model=costs_by_model,
                calls_by_model=calls_by_model,
                tokens_by_model=tokens_by_model,
            )

    def get_detailed_costs(self, limit: int = 50) -> list[APICall]:
        """
        Get detailed cost breakdown of recent API calls.

        @param limit: Maximum number of calls to return
        @return: List of recent API calls with full details
        """
        with self._lock:
            return self._api_calls[-limit:] if self._api_calls else []

    def reset_session(self) -> None:
        """Reset all session tracking data."""
        with self._lock:
            self._api_calls.clear()
            self._session_costs = dict.fromkeys(APIProvider, 0.0)
            self._session_calls = dict.fromkeys(APIProvider, 0)
            self._start_time = datetime.now()
            logger.info("Cost tracking session reset")

    def snapshot_by_context(
        self,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> tuple[list[APICall], dict[str, Any]]:
        """
        Get API calls filtered by context and return aggregated totals.

        @param poster_id: Filter by poster ID (optional)
        @param run_id: Filter by run ID (optional)
        @param stage: Filter by stage (optional)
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

            # Aggregate totals
            totals = {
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

                # Extract token counts from metadata
                totals["tokens_input_total"] += call.metadata.get("input_tokens", 0)
                totals["tokens_output_total"] += call.metadata.get("output_tokens", 0)
                totals["queries_total"] += call.metadata.get("queries", 0)

            return filtered_calls, totals

    async def flush_to_db(
        self,
        poster_id: str,
        run_id: str,
        stage: str,
        conn: Any,  # asyncpg.Connection
    ) -> None:
        """
        Persist tracked API calls to database and update poster_costs aggregate.

        @param poster_id: Poster UUID
        @param run_id: Run UUID for this stage execution
        @param stage: Stage name (e.g., 'pre_enrichment', 'deep_enrichment')
        @param conn: Database connection (asyncpg.Connection)
        """
        # Get calls for this context
        calls, totals = self.snapshot_by_context(poster_id=poster_id, run_id=run_id, stage=stage)

        if not calls:
            logger.debug(
                f"No API calls to flush for poster_id={poster_id}, run_id={run_id}, stage={stage}"
            )
            return

        logger.info(
            f"Flushing {len(calls)} API calls to DB for poster_id={poster_id}, stage={stage}"
        )

        # Map APIProvider enum values to database provider strings
        provider_map = {
            APIProvider.OPENROUTER: "openrouter",
            APIProvider.GOOGLE_CSE: "google_cse",
            APIProvider.GOOGLE_PLACES: "google_places",
            APIProvider.FIRECRAWL: "firecrawl",
            APIProvider.SPOTIFY: "spotify",
            APIProvider.TAVILY: "tavily",
            APIProvider.GOOGLE_KG: "google_kg",
            APIProvider.WIKIPEDIA: "wikipedia",
            APIProvider.EXA: "exa",
        }

        # Insert individual API call metrics
        insert_query = """
            INSERT INTO api_call_metrics (
                poster_id, run_id, stage, provider, model, operation,
                tokens_input, tokens_output, queries_count, cost_usd,
                metadata, duration_ms, success, error_message
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
        """

        for call in calls:
            provider_str = provider_map.get(call.provider, call.provider.value)
            model = call.metadata.get("model")
            operation = call.metadata.get("operation")
            tokens_input = call.metadata.get("input_tokens", 0)
            tokens_output = call.metadata.get("output_tokens", 0)
            queries_count = call.metadata.get("queries", 0)

            await conn.execute(
                insert_query,
                poster_id,
                run_id,
                stage,
                provider_str,
                model,
                operation,
                tokens_input,
                tokens_output,
                queries_count,
                float(call.cost),
                json.dumps(call.metadata),
                float(call.duration_ms),
                call.success,
                call.error_message,
            )

        # Update or insert poster_costs aggregate
        # Calculate per-provider costs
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
            f"Flushed costs to DB: poster_id={poster_id}, "
            f"total=${totals['total_cost']:.6f}, "
            f"calls={totals['total_calls']}"
        )


# Global cost tracker instance
_global_cost_tracker: Optional[CostTracker] = None
_tracker_lock = threading.Lock()


def get_global_cost_tracker() -> CostTracker:
    """Get or create global cost tracker instance (thread-safe singleton)."""
    global _global_cost_tracker

    if _global_cost_tracker is None:
        with _tracker_lock:
            if _global_cost_tracker is None:
                _global_cost_tracker = CostTracker()

    return _global_cost_tracker


def format_cost_summary(summary: CostSummary) -> str:
    """
    Format cost summary for display with model-level breakdown.

    @param summary: Cost summary to format
    @return: Formatted cost summary string with detailed model breakdown
    """
    lines = [
        "=== COST SUMMARY ===",
        f"Total Cost: ${summary.total_cost:.6f}",
        f"Total Calls: {summary.call_count}",
        f"Time Period: {summary.time_period}",
        f"Last Updated: {summary.last_updated.isoformat()}",
        "",
    ]

    # Provider-level summary
    lines.append("Costs by Provider:")
    for provider, cost in summary.costs_by_provider.items():
        calls = summary.calls_by_provider[provider]
        if calls > 0:
            avg_cost = cost / calls
            lines.append(
                f"  {provider.value}: ${cost:.6f} ({calls} calls, avg ${avg_cost:.6f}/call)"
            )

    # Model-level breakdown for OpenRouter
    if summary.costs_by_model:
        lines.append("")
        lines.append("OpenRouter Model Breakdown:")
        for model, cost in summary.costs_by_model.items():
            calls = summary.calls_by_model.get(model, 0)
            tokens = summary.tokens_by_model.get(model, {"input": 0, "output": 0})

            if calls > 0:
                avg_cost = cost / calls
                total_tokens = tokens["input"] + tokens["output"]
                cost_per_1k_tokens = (cost / total_tokens * 1000) if total_tokens > 0 else 0

                lines.append(f"  {model}:")
                lines.append(f"    Cost: ${cost:.6f} ({calls} calls, avg ${avg_cost:.6f}/call)")
                lines.append(
                    f"    Tokens: {tokens['input']:,} input + {tokens['output']:,} output = {total_tokens:,} total"
                )
                lines.append(f"    Efficiency: ${cost_per_1k_tokens:.6f} per 1K tokens")

    return "\n".join(lines)


# Decorator for automatic cost tracking
def track_api_cost(provider: APIProvider):
    """
    Decorator to automatically track API costs.

    Usage:
        @track_api_cost(APIProvider.OPENROUTER)
        def make_openrouter_call(self, ...):
            # Your API call logic
            cost = self.cost_tracker.calculate_openrouter_cost(...)
            return result, cost
    """

    def decorator(func):
        def wrapper(*args, **kwargs):
            start_time = time.time()
            success = True
            error_message = None
            cost = 0.0

            try:
                result = func(*args, **kwargs)

                # Extract cost from result if it's a tuple
                if isinstance(result, tuple) and len(result) >= TUPLE_MIN_LENGTH:
                    actual_result, cost = result[0], result[1]
                    result = actual_result

                return result

            except Exception as e:
                success = False
                error_message = str(e)
                raise

            finally:
                duration_ms = (time.time() - start_time) * 1000
                tracker = get_global_cost_tracker()
                tracker.track_api_call(
                    provider=provider,
                    cost=cost,
                    duration_ms=duration_ms,
                    success=success,
                    error_message=error_message,
                )

        return wrapper

    return decorator
