"""Search adapters for the agent service."""

from apps.agent.search.constants import (
    AGGREGATOR_DOMAINS,
    DEFAULT_MAX_CANDIDATES,
    LOW_CONFIDENCE_THRESHOLD,
    SOCIAL_DOMAINS,
    TICKETING_DOMAINS,
)
from apps.agent.search.exa_client import (
    ExaContentsResponse,
    ExaSearchResponse,
    ExaSearchResult,
    build_contents_payload,
    build_search_payload,
    exa_get_contents,
    exa_search,
)
from apps.agent.search.metrics import (
    SearchOperation,
    UsageEstimate,
    estimate_contents_units,
    estimate_search_units,
    record_search_metrics,
)
from apps.agent.search.models import (
    CandidateType,
    SearchCandidate,
    SearchContext,
    SearchEvidence,
)
from apps.agent.search.overrides import (
    ResolvedSearchConfig,
    SearchOverrides,
    resolve_overrides,
)
from apps.agent.search.query_builder import (
    build_entity_queries,
    build_event_queries,
    build_ticketing_queries,
)
from apps.agent.search.ranking import (
    RankingWeights,
    candidates_from_exa,
    rank_candidates,
    rank_candidates_batch,
    score_candidate,
    select_best_event_ticketing_pair,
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
    "rank_candidates_batch",
    "select_best_event_ticketing_pair",
    "resolve_overrides",
    "ResolvedSearchConfig",
    "record_search_metrics",
    "score_candidate",
]
