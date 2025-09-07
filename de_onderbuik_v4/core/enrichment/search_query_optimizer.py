"""
Search Query Optimizer - Provider-Specific Short Query Selection

Purpose:
    Pure functional utilities to generate, score, and select short, high-precision
    search queries for enrichment providers from extraction outputs.

Critical Components:
    - generate_candidate_queries: Build normalized candidates from extraction data
    - score_query: Score a query for a given provider under constraints
    - select_queries: Choose the best query per provider

Navigation Guide:
    1. Start with select_queries for main selection logic
    2. See generate_candidate_queries for normalization heuristics
    3. See default constraints at bottom for provider caps

Design Decisions:
    - Functional, stateless utilities for reproducibility and testability
    - Token-like cap via simple whitespace split to avoid long strings
    - Gentle heuristics: reward distinctiveness, penalize length and generic words

Dependencies:
    - Used by: enrichment pipeline orchestrator and providers
    - Depends on: None (pure Python)
    - External: None

Example Usage:
    candidates = generate_candidate_queries(extraction_result)
    query_for_kg = select_queries(candidates, provider='google_kg')['google_kg']

"""

from typing import Dict, List, Any
import re

GENERIC_WORDS = set([
    'event', 'show', 'concert', 'live', 'music', 'night', 'party', 'festival', 'the', 'a', 'an'
])

def _normalize(text: str) -> str:
    text = (text or '').strip()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[\u2600-\u27BF]", "", text)
    return text

def _token_count(text: str) -> int:
    return len([t for t in text.split() if t])

def generate_candidate_queries(extraction_result: Any) -> Dict[str, List[str]]:
    """
    Generate normalized candidate queries from extraction output.

    @param extraction_result: ExtractionResult-like object with event_data and search_strings
    @return: Dict with keys 'entity', 'venue', 'event' mapping to candidate lists
    """
    candidates: Dict[str, List[str]] = {"entity": [], "venue": [], "event": []}

    ss = getattr(extraction_result, 'search_strings', {}) or {}
    for key in ("entity", "venue", "event"):
        entry = ss.get(key, {}) or {}
        primary = _normalize(entry.get("primary", ""))
        alts = [
            _normalize(a) for a in (entry.get("alternates") or [])
            if _normalize(a)
        ]
        pool = []
        if primary:
            pool.append(primary)
        pool.extend([a for a in alts if a and a != primary])
        # De-duplicate preserving order
        seen = set()
        uniq = []
        for p in pool:
            if p not in seen:
                seen.add(p)
                uniq.append(p)
        candidates[key] = uniq[:5]

    return candidates

def score_query(query: str, provider: str, max_tokens: int) -> float:
    """
    Score a query for a provider under a token cap.

    @param query: Candidate query string
    @param provider: Provider name ('google_kg'|'tavily')
    @param max_tokens: Maximum token-like words allowed
    @return: Score (higher is better)
    """
    if not query:
        return 0.0

    tokens = [t.lower() for t in query.split() if t]
    length_penalty = 0.0
    if _token_count(query) > max_tokens:
        length_penalty = 0.5

    generic_penalty = sum(1 for t in tokens if t in GENERIC_WORDS) * 0.05

    # Distinctiveness: reward presence of capitalized tokens or multiword entities
    distinctiveness = 0.0
    if any(t[0:1].isupper() for t in query.split()):
        distinctiveness += 0.2
    if len(query.split()) >= 2:
        distinctiveness += 0.1

    base = 1.0 + distinctiveness
    score = base - length_penalty - generic_penalty
    return max(score, 0.0)

def select_queries(candidates: Dict[str, List[str]],
                   provider: str,
                   constraints: Dict[str, int] | None = None) -> Dict[str, str]:
    """
    Select best query per type for a provider.

    @param candidates: Dict mapping 'entity'|'venue'|'event' to candidate lists
    @param provider: 'google_kg' or 'tavily'
    @param constraints: Optional dict with 'max_tokens' per provider
    @return: Dict with provider-specific selected queries {'google_kg': '...', 'tavily': '...'}
    """
    constraints = constraints or {}
    max_tokens = constraints.get(provider, 8 if provider == 'google_kg' else 12)

    # Strategy: prefer venue/entity over event for KG; allow richer for Tavily
    search_pool: List[str] = []
    if provider == 'google_kg':
        search_pool.extend(candidates.get('venue', []))
        search_pool.extend(candidates.get('entity', []))
        if not search_pool:
            search_pool.extend(candidates.get('event', []))
    else:  # tavily
        search_pool.extend(candidates.get('event', []))
        search_pool.extend(candidates.get('entity', []))
        search_pool.extend(candidates.get('venue', []))

    best = ''
    best_score = -1.0
    for q in search_pool:
        s = score_query(q, provider, max_tokens)
        if s > best_score:
            best_score = s
            best = q

    return {provider: best}


