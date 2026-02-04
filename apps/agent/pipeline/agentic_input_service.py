"""Agentic input orchestration for search + scrape + synthesis."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from apps.agent.pipeline.input_mapping import build_upload_request_payload
from apps.agent.pipeline.scrape_websites import scrape_websites
from apps.agent.search import (
    SearchCandidate,
    SearchContext,
    SearchOverrides,
    build_entity_queries,
    build_event_queries,
    build_ticketing_queries,
    candidates_from_exa,
    exa_search,
    rank_candidates,
    select_best_event_ticketing_pair,
)
from apps.agent.util.run_artifacts import (
    append_event,
    ensure_run_dir_async,
    write_artifact,
)
from apps.agent.util.url_filters import is_social_url

SearchFn = Callable[..., Awaitable[Any]]
ScrapeFn = Callable[..., Awaitable[dict[str, Any]]]

MAX_EVENT_QUERIES = 4
MAX_TICKET_QUERIES = 4
MAX_ENTITY_QUERIES = 12
MAX_EVENT_RESULTS = 8
MAX_TICKET_RESULTS = 8
MAX_ENTITY_RESULTS = 12
MAX_SCRAPE_URLS = 20
MAX_TRACE_HIGHLIGHTS = 3


@dataclass(frozen=True)
class AgenticInputResult:
    payload: dict[str, Any]
    event_candidate: SearchCandidate | None
    ticketing_candidate: SearchCandidate | None
    entity_candidates: list[SearchCandidate]
    scrape_result: dict[str, Any] | None


def _dedupe_candidates(candidates: list[SearchCandidate]) -> list[SearchCandidate]:
    seen: set[str] = set()
    unique: list[SearchCandidate] = []
    for candidate in candidates:
        key = candidate.url.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(candidate)
    return unique


def _collect_highlights(candidates: list[SearchCandidate]) -> list[str]:
    highlights: list[str] = []
    for candidate in candidates:
        if candidate.highlights:
            highlights.extend(candidate.highlights[:2])
    return highlights


def _candidate_trace(candidate: SearchCandidate | None) -> dict[str, Any] | None:
    if not candidate:
        return None
    evidence = candidate.evidence
    highlights: list[str] = []
    if evidence and evidence.highlights:
        highlights = evidence.highlights[:MAX_TRACE_HIGHLIGHTS]
    elif candidate.highlights:
        highlights = candidate.highlights[:MAX_TRACE_HIGHLIGHTS]
    return {
        "url": candidate.url,
        "title": candidate.title,
        "domain": candidate.domain,
        "score": candidate.score,
        "evidence": {
            "matched_fields": evidence.matched_fields if evidence else [],
            "score_components": evidence.score_components if evidence else {},
            "confidence": evidence.confidence if evidence else candidate.score,
            "low_confidence": evidence.low_confidence if evidence else True,
            "notes": evidence.notes if evidence else [],
            "highlights": highlights,
        },
    }


async def _run_queries(
    queries: list[str],
    *,
    candidate_type: str,
    overrides: SearchOverrides | None,
    run_id: str | None,
    search_fn: SearchFn,
    stage: str,
    limit: int,
) -> list[SearchCandidate]:
    async def _run_query(query: str) -> list[SearchCandidate]:
        response = await search_fn(
            query,
            run_id=run_id,
            stage=stage,
            overrides=overrides,
        )
        return candidates_from_exa(response.results, candidate_type)

    tasks = [_run_query(query) for query in queries[:limit]]
    if not tasks:
        return []
    results = await asyncio.gather(*tasks)
    collected = [candidate for batch in results for candidate in batch]
    return _dedupe_candidates(collected)


async def collect_agentic_inputs(
    *,
    context: SearchContext,
    overrides: SearchOverrides | None = None,
    run_id: str | None = None,
    search_fn: SearchFn = exa_search,
    scrape_fn: ScrapeFn = scrape_websites,
) -> AgenticInputResult:
    """Run search + ranking + scrape and produce upload payload."""

    event_queries = build_event_queries(context)
    ticket_queries = build_ticketing_queries(context)
    entity_queries = build_entity_queries(context)

    event_candidates, ticket_candidates, entity_candidates = await asyncio.gather(
        _run_queries(
            event_queries,
            candidate_type="event",
            overrides=overrides,
            run_id=run_id,
            search_fn=search_fn,
            stage="search_event",
            limit=MAX_EVENT_QUERIES,
        ),
        _run_queries(
            ticket_queries,
            candidate_type="ticketing",
            overrides=overrides,
            run_id=run_id,
            search_fn=search_fn,
            stage="search_ticketing",
            limit=MAX_TICKET_QUERIES,
        ),
        _run_queries(
            entity_queries,
            candidate_type="entity",
            overrides=overrides,
            run_id=run_id,
            search_fn=search_fn,
            stage="search_entity",
            limit=MAX_ENTITY_QUERIES,
        ),
    )

    ranked_events = rank_candidates(
        event_candidates,
        context,
        candidate_type="event",
        limit=MAX_EVENT_RESULTS,
    )
    ranked_tickets = rank_candidates(
        ticket_candidates,
        context,
        candidate_type="ticketing",
        limit=MAX_TICKET_RESULTS,
    )
    ranked_entities = rank_candidates(
        entity_candidates,
        context,
        candidate_type="entity",
        limit=MAX_ENTITY_RESULTS,
    )

    event_candidate, ticketing_candidate, selection_notes = select_best_event_ticketing_pair(
        ranked_events,
        ranked_tickets,
    )
    top_entities = ranked_entities[:MAX_ENTITY_RESULTS]

    candidate_urls: list[str] = [
        candidate.url
        for candidate in (ranked_events + ranked_tickets + top_entities)
        if candidate.url
    ]
    candidate_urls = list(dict.fromkeys(candidate_urls))

    urls_to_scrape = [url for url in candidate_urls if not is_social_url(url)]
    if MAX_SCRAPE_URLS and len(urls_to_scrape) > MAX_SCRAPE_URLS:
        urls_to_scrape = urls_to_scrape[:MAX_SCRAPE_URLS]

    scrape_result = None
    if urls_to_scrape:
        scrape_result = await scrape_fn(
            urls_to_scrape,
            poster_text=context.instagram_caption,
            run_id=run_id,
            stage="scrape",
        )

    evidence_highlights = _collect_highlights(ranked_events + ranked_tickets + top_entities)

    payload_result = build_upload_request_payload(
        context=context,
        event_candidate=event_candidate,
        ticketing_candidate=ticketing_candidate,
        entity_candidates=top_entities,
        venue_place_id=None,
        evidence_highlights=evidence_highlights,
        candidate_urls=candidate_urls,
    )
    payload = payload_result.payload

    if run_id:
        run_dir = await ensure_run_dir_async(run_id)
        await write_artifact(
            run_dir,
            "agentic_trace.json",
            {
                "queries": {
                    "event": event_queries[:MAX_EVENT_QUERIES],
                    "ticketing": ticket_queries[:MAX_TICKET_QUERIES],
                    "entity": entity_queries[:MAX_ENTITY_QUERIES],
                },
                "selected": {
                    "event": _candidate_trace(event_candidate),
                    "ticketing": _candidate_trace(ticketing_candidate),
                    "entities": [_candidate_trace(candidate) for candidate in top_entities],
                },
                "scrape_urls": urls_to_scrape,
                "evidence_highlights": evidence_highlights[: MAX_TRACE_HIGHLIGHTS * 2],
                "selection_notes": selection_notes,
            },
            artifact_kind="agentic_trace",
        )
        await write_artifact(
            run_dir,
            "search_candidates.json",
            {
                "event": [candidate.model_dump() for candidate in ranked_events],
                "ticketing": [candidate.model_dump() for candidate in ranked_tickets],
                "entity": [candidate.model_dump() for candidate in ranked_entities],
            },
            artifact_kind="search_candidates",
        )
        if scrape_result:
            await write_artifact(
                run_dir,
                "scrape_results.json",
                scrape_result,
                artifact_kind="scrape_results",
            )
        await write_artifact(
            run_dir,
            "inputs.json",
            payload,
            artifact_kind="inputs",
        )
        if payload_result.invalid_urls:
            await write_artifact(
                run_dir,
                "invalid_urls.json",
                payload_result.invalid_urls,
                artifact_kind="invalid_urls",
                event_type="artifact_written",
            )
            await append_event(
                run_dir,
                {
                    "type": "input_url_validation_failed",
                    "payload": {"invalid_urls": payload_result.invalid_urls},
                },
            )
        await append_event(
            run_dir,
            {
                "type": "agentic_inputs_compiled",
                "payload": {
                    "event_url": event_candidate.url if event_candidate else None,
                    "ticketing_url": ticketing_candidate.url if ticketing_candidate else None,
                },
            },
        )
        await append_event(
            run_dir,
            {
                "type": "agentic_trace",
                "payload": {
                    "queries": {
                        "event": event_queries[:MAX_EVENT_QUERIES],
                        "ticketing": ticket_queries[:MAX_TICKET_QUERIES],
                        "entity": entity_queries[:MAX_ENTITY_QUERIES],
                    },
                    "selected": {
                        "event": _candidate_trace(event_candidate),
                        "ticketing": _candidate_trace(ticketing_candidate),
                        "entities": [_candidate_trace(candidate) for candidate in top_entities],
                    },
                },
            },
        )

    return AgenticInputResult(
        payload=payload,
        event_candidate=event_candidate,
        ticketing_candidate=ticketing_candidate,
        entity_candidates=top_entities,
        scrape_result=scrape_result,
    )


__all__ = ["AgenticInputResult", "collect_agentic_inputs"]
