"""Search adapters for the agentic gateway."""

from apps.agentic_gateway.search.constants import (
    AGGREGATOR_DOMAINS,
    DEFAULT_MAX_CANDIDATES,
    LOW_CONFIDENCE_THRESHOLD,
    SOCIAL_DOMAINS,
    TICKETING_DOMAINS,
)
from apps.agentic_gateway.search.exa_client import (
    ExaContentsResponse,
    ExaSearchResponse,
    ExaSearchResult,
    build_contents_payload,
    build_search_payload,
    exa_get_contents,
    exa_search,
)
from apps.agentic_gateway.search.metrics import (
    SearchOperation,
    UsageEstimate,
    estimate_contents_units,
    estimate_search_units,
    record_search_metrics,
)
from apps.agentic_gateway.search.models import (
    CandidateType,
    SearchCandidate,
    SearchContext,
    SearchEvidence,
)
from apps.agentic_gateway.search.overrides import (
    ResolvedSearchConfig,
    SearchOverrides,
    resolve_overrides,
)
from apps.agentic_gateway.search.query_builder import (
    build_entity_queries,
    build_event_queries,
    build_ticketing_queries,
)
from apps.agentic_gateway.search.ranking import (
    RankingWeights,
    candidates_from_exa,
    rank_candidates,
    score_candidate,
)

__all__ = [
    "AGGREGATOR_DOMAINS",
    "CandidateType",
    "DEFAULT_MAX_CANDIDATES",
    "ExaContentsResponse",
    "ExaSearchResponse",
    "ExaSearchResult",
    "LOW_CONFIDENCE_THRESHOLD",
    "RankingWeights",
    "SOCIAL_DOMAINS",
    "SearchCandidate",
    "SearchContext",
    "SearchEvidence",
    "SearchOperation",
    "SearchOverrides",
    "TICKETING_DOMAINS",
    "UsageEstimate",
    "build_contents_payload",
    "build_entity_queries",
    "build_event_queries",
    "build_search_payload",
    "build_ticketing_queries",
    "candidates_from_exa",
    "exa_get_contents",
    "exa_search",
    "estimate_contents_units",
    "estimate_search_units",
    "rank_candidates",
    "resolve_overrides",
    "ResolvedSearchConfig",
    "record_search_metrics",
    "score_candidate",
]
