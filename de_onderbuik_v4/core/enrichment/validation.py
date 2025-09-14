"""
Enrichment Validation & Compilation - Pure Functional Module

Purpose:
    Validate enrichment results against original extraction context,
    assign relevance scores, decide keep/remove/flag, prune payloads,
    and compile a curated final metadata dict for ChromaDB `events`.

Design:
    - Pure functions, no I/O or globals
    - Deterministic scoring with configurable weights
    - Epytext docstrings, full type hints

Key Functions:
    - build_validation_context
    - score_enrichment
    - prune_enrichment
    - validate_enrichment
    - compile_final_event_metadata
"""

from __future__ import annotations

from typing import Dict, Any, List, Tuple
import unicodedata
import re
from statistics import mean

from ..contracts.enrichment import ValidationResult, ValidationItem, ValidationDecision


# =============================================================================
# Utilities
# =============================================================================

def _ascii_fold(text: str) -> str:
    """ASCII-fold and lowercase a string."""
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(c for c in normalized if not unicodedata.combining(c)).lower()


def _tokenize(text: str) -> List[str]:
    """Safe tokenization into lowercase ASCII words."""
    text = _ascii_fold(text)
    return re.findall(r"[a-z0-9]+", text)


# =============================================================================
# Core API
# =============================================================================

def build_validation_context(extraction: Dict[str, Any], enrichment_item: Dict[str, Any]) -> Dict[str, Any]:
    """
    Build canonical, normalized context for scoring.

    @param extraction: Original extraction context (event title, venue, date, location, disambiguation)
    @param enrichment_item: Provider result item (provider, data, types, url, name)
    @return: Normalized context dictionary
    """
    title = extraction.get("title") or extraction.get("event_name") or ""
    venue = extraction.get("venue") or extraction.get("venue_name") or ""
    city = extraction.get("city") or extraction.get("location_city") or ""
    year = extraction.get("date", "")[:4] if isinstance(extraction.get("date"), str) else ""

    item_name = enrichment_item.get("name") or enrichment_item.get("entity_name") or ""
    item_types = enrichment_item.get("types") or []
    item_url = enrichment_item.get("website") or enrichment_item.get("wikipedia_url") or enrichment_item.get("url") or ""
    item_desc = enrichment_item.get("description") or enrichment_item.get("summary") or ""

    return {
        "title_tokens": _tokenize(title),
        "venue_tokens": _tokenize(venue),
        "city_tokens": _tokenize(city),
        "year": year,
        "item_name_tokens": _tokenize(item_name),
        "item_types": [t.lower() for t in item_types if isinstance(t, str)],
        "item_url": item_url,
        "item_desc_tokens": _tokenize(item_desc)
    }


def score_enrichment(context: Dict[str, Any], weights: Dict[str, float] | None = None) -> Tuple[float, List[str]]:
    """
    Score enrichment relevance based on token overlap and type/location hints.

    @param context: Normalized validation context
    @param weights: Optional weights for components
    @return: (score in [0,1], reasons list)
    """
    w = {
        "name": 0.35,
        "type": 0.20,
        "location": 0.15,
        "url": 0.15,
        "temporal": 0.10,
        "snippet": 0.05
    }
    if weights:
        w.update(weights)

    reasons: List[str] = []
    score = 0.0

    # Name match: overlap between item_name_tokens and title/venue tokens
    name_overlap = len(set(context["item_name_tokens"]) & (set(context["title_tokens"]) | set(context["venue_tokens"])) )
    if name_overlap > 0:
        score += w["name"]
        reasons.append(f"name_overlap:{name_overlap}")

    # Type alignment: prefer venue/event/organization/artist when venue/entity expected
    preferred_types = {"venue", "place", "organization", "artist", "band", "event"}
    type_overlap = len(preferred_types & set(context["item_types"]))
    if type_overlap > 0:
        score += w["type"]
        reasons.append(f"type_overlap:{type_overlap}")

    # Location consistency: city token appears in item_desc or name
    city_tokens = set(context["city_tokens"]) if context["city_tokens"] else set()
    if city_tokens & set(context["item_desc_tokens"]) or city_tokens & set(context["item_name_tokens"]):
        score += w["location"]
        reasons.append("location_match")

    # URL quality: prefer official domains; simple heuristic (homepage if present)
    url = context["item_url"] or ""
    if url:
        score += w["url"] * 0.66  # partial credit for having a URL
        reasons.append("has_url")
        if any(host in url for host in [".nl", ".com", ".org"]):
            score += w["url"] * 0.34
            reasons.append("url_tld_ok")

    # Temporal hint: year token appears in desc tokens
    year = context["year"]
    if year and year.isdigit() and year in context["item_desc_tokens"]:
        score += w["temporal"]
        reasons.append("temporal_year_match")

    # Snippet relevance: minimal boost if any overlap with title/venue
    if set(context["item_desc_tokens"]) & (set(context["title_tokens"]) | set(context["venue_tokens"])):
        score += w["snippet"]
        reasons.append("snippet_overlap")

    # Bound score to [0,1]
    score = max(0.0, min(1.0, score))
    return score, reasons


def prune_enrichment(enrichment_item: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
    """
    Prune enrichment to minimal, consistent structure.

    @param enrichment_item: Raw provider item
    @param context: Validation context (unused except for future policies)
    @return: Pruned dict
    """
    pruned = {}
    # Keep a stable subset of fields commonly used downstream
    for key in [
        "name", "types", "description", "website", "wikipedia_url",
        "formatted_address", "rating", "user_ratings_total", "price_level",
        "formatted_phone_number"
    ]:
        if key in enrichment_item and enrichment_item[key] is not None:
            pruned[key] = enrichment_item[key]
    return pruned


def validate_enrichment(
    extraction: Dict[str, Any],
    enrichment_results: Dict[str, Any],
    thresholds: Dict[str, float] | None = None
) -> ValidationResult:
    """
    Validate enrichment results and produce decisions.

    @param extraction: Original extraction context
    @param enrichment_results: Aggregated results (e.g., venue_details, artist_details[])
    @param thresholds: {"min_relevance": float}
    @return: ValidationResult
    """
    min_rel = (thresholds or {}).get("min_relevance", 0.6)
    items: List[ValidationItem] = []

    def _process(item: Dict[str, Any], provider: str) -> None:
        ctx = build_validation_context(extraction, item)
        score, reasons = score_enrichment(ctx)
        decision = ValidationDecision.KEEP if score >= min_rel else ValidationDecision.REMOVE
        items.append({
            "provider": provider,
            "score": score,
            "decision": decision,
            "reasons": reasons,
            "pruned": prune_enrichment(item, ctx),
            "raw_id": str(item.get("kg_id") or item.get("place_id") or item.get("id") or ""),
            "url": item.get("website") or item.get("wikipedia_url") or item.get("url") or "",
            "types": item.get("types") or []
        })

    # Venue (single dict)
    venue = enrichment_results.get("venue_details") or {}
    if venue:
        _process(venue, provider=str(venue.get("source", "unknown")))

    # Artists (list of dict)
    for art in enrichment_results.get("artist_details") or []:
        _process(art, provider=str(art.get("source", "unknown")))

    kept_scores = [it["score"] for it in items if it["decision"] == ValidationDecision.KEEP]
    result: ValidationResult = {
        "items": items,
        "kept_count": sum(1 for it in items if it["decision"] == ValidationDecision.KEEP),
        "removed_count": sum(1 for it in items if it["decision"] == ValidationDecision.REMOVE),
        "flagged_count": sum(1 for it in items if it["decision"] == ValidationDecision.FLAG_FOR_REVIEW),
        "relevance_mean": (mean(kept_scores) if kept_scores else 0.0)
    }
    return result


def compile_final_event_metadata(
    original_event: Dict[str, Any],
    validation: ValidationResult,
) -> Dict[str, Any]:
    """
    Compile curated final metadata for ChromaDB `events` collection.

    @param original_event: Event metadata as stored in ChromaDB
    @param validation: ValidationResult from validate_enrichment
    @return: Metadata dict suitable for update()
    """
    meta: Dict[str, Any] = {
        "enriched": True,
        "enrichment_sources": list({it.get("provider", "unknown") for it in validation.get("items", [])}),
        "validation_items_kept": validation.get("kept_count", 0),
        "validation_relevance_mean": validation.get("relevance_mean", 0.0)
    }

    # Map venue fields if a kept venue exists
    kept_items = [it for it in validation.get("items", []) if it.get("decision") == ValidationDecision.KEEP]
    kept_venue = next((it for it in kept_items if "place" in (it.get("types") or []) or "venue" in (it.get("types") or [])), None)
    if kept_venue:
        v = kept_venue["pruned"]
        if "rating" in v:
            meta["venue_rating"] = v["rating"]
        if "user_ratings_total" in v:
            meta["venue_reviews_count"] = v["user_ratings_total"]
        if "formatted_address" in v:
            meta["venue_address"] = v["formatted_address"]

    # Derive optional fields (examples) from kept items (packages/accessibility best-effort)
    # Keep conservative: only set when obvious keys are present
    for it in kept_items:
        p = it["pruned"]
        if isinstance(p.get("description"), str):
            desc = p["description"].lower()
            if any(k in desc for k in ["wheelchair", "accessible"]):
                meta["wheelchair_accessible"] = True

    return meta


