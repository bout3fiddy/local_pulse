## Recipe 017 — Sprint 1: Search String Generation for Enrichment APIs

Purpose:
Define the end-to-end implementation steps to generate, optimize, and apply short, high-precision search strings derived from poster extraction for downstream enrichment providers (Google Knowledge Graph and Tavily), removing all hardcoded location bias and ensuring global applicability.

References:

- System principles: docs/SYSTEM_PROMPT.md (functional patterns, rich logging, contracts first, small files)
- Product intent: docs/PRODUCT_VISION.md (context-first, English internally, organizer→seeker flow)
- Navigation: docs/v4/NAVIGATION_GUIDE.md (components and file locations)
- Execution workflow: docs/EXECUTION_FLOW.md (how to implement and validate)
- Problem statement: docs/v4/progress/issues_to_resolve.md (Sprint 1 section)

Acceptance Criteria (must all pass):

- Search strings are produced by the extraction layer and available to the enrichment pipeline.
- No hardcoded location context anywhere (e.g., no default "Utrecht").
- Queries are globally robust and work for venues, generic entities, and events.
- Query length constraints respected: short, discriminative strings, typically entity name plus up to two qualifiers.
- Providers (Google KG, Tavily) actually consume these search strings.
- Rich, structured logging includes candidate queries, selected query, provider, and results metadata.
- Tests cover happy paths, edge cases, and error conditions; all pass via Poetry.
- Real-poster enrichment tests validate outputs against human-curated references using files under tests/example/.
- Real-poster tests automatically iterate over all fixed poster files in tests/example/.

Scope:

- Extraction outputs: add optional search string fields in results, keeping backward compatibility.
- New optimizer: create a pure functional query optimizer to generate, score, and select provider-specific queries.
- Enrichment pipeline: wire search strings from extraction → optimizer → providers.
- Providers: accept an override search_query and remove any location hardcoding.
- Tests and observability: comprehensive unit + integration tests and structured logs/metrics.

Out of Scope:

- Changing provider APIs beyond adding an optional search_query parameter.
- Any UI modifications.

Note:

Entities are usually performers in an event, which can be speakers in a speaking event, someone leading a workshop, a chef, a famous personality, musician/band, entity, organisation, company, team, or nobody at all. It is important that we do not hardcode what we think an entity is, except the fact that the entity is associated with an event.

High-Level Design (functional, contract-first):

- Contract extension: augment extraction result contract with optional search_strings while preserving existing fields, so existing callers continue to work.
- English internally: normalize candidate queries to English when possible; providers receive concise, ASCII-safe strings.
- Optimizer: stateless, pure functions returning deterministic, constrained strings per provider with length and distinctiveness scoring.
- Fallbacks: if search strings are unavailable, derive minimally viable query from extracted primary entity name.

Deliverables:

- Contract update in core/contracts/extraction.py (optional fields only)
- Extraction changes in core/extraction/unified.py to emit search strings
- New module core/enrichment/search_query_optimizer.py (pure functions)
- Pipeline wiring in core/enrichment/pipeline_orchestrator.py
- Provider updates in core/services/providers/tavily_provider.py and core/services/providers/google_kg_provider.py
- Removal of all hardcoded location defaults
- Config knobs in core/services/service_config.py (per-provider query caps)
- Tests in tests/unit and tests/integration; logs and metrics

Implementation Steps (follow docs/EXECUTION_FLOW.md):

1. Contracts — Extend extraction result with optional search strings

   - File: de_onderbuik_v4/core/contracts/extraction.py
   - Action:
     - Add an optional field to the extraction output structure, e.g.:
       - search_strings: Optional[dict] with keys {"entity", "venue", "event"}
       - Each key maps to {"primary": str, "alternates": list[str]} (alternates limited to 3)
     - Keep backward compatibility (all new fields Optional with sane defaults).
     - Add Epytext docstrings describing purpose, constraints, and examples.

2. Extraction — Emit candidate search strings

   - File: de_onderbuik_v4/core/extraction/unified.py
   - Action:
     - From extracted fields (entity/entity names, venue names, event titles, date, city/country if confidently parsed), construct concise candidate search strings:
       - Normalize: ASCII-safe, collapse whitespace, remove emojis/rare punctuation.
       - Keep short: name + up to 2 qualifiers (e.g., city, known alias, date token like "2025") when confidence is high.
       - English internally: if non-English detected, include English transliteration or English alias when available.
     - Populate search_strings in the extraction result; do not block if construction fails.
     - Log at DEBUG: extraction_id, correlation_id, extracted entities, preliminary candidates (redact PII if any).

3. Optimizer — Create provider-agnostic query optimizer

   - New File: de_onderbuik_v4/core/enrichment/search_query_optimizer.py
   - Action (pure functions, functional style, Epytext docstrings):
     - generate_candidate_queries(extraction) -> dict[str, list[str]]
       - Merge extraction-provided candidates with heuristics:
         - Distinctiveness boost: include unique tokens (aliases, neighborhood) if confidence high.
         - Penalize: overlong phrases, generic words ("event", "show", "music"), ambiguous dates.
     - score_query(query, provider, constraints) -> float
       - Penalize length > max_tokens, non-ASCII, low distinctiveness, mismatched location confidence.
       - Reward inclusion of distinctive entity tokens and high-confidence location tokens.
     - select_queries(candidates, provider, constraints) -> str
       - Choose top-scoring query per provider under constraints.
     - Constraints:
       - Google KG: prefer precise entity/venue names, short; add city only if high confidence; tokens ≤ 8.
       - Tavily: allow slightly more descriptive phrase; tokens ≤ 12.
     - Provide defaults via simple dataclass or dict for constraints; ensure no global state.

4. Pipeline — Wire optimizer into enrichment flow

   - File: de_onderbuik_v4/core/enrichment/pipeline_orchestrator.py
   - Action:
     - Before calling providers, invoke optimizer to select provider-specific query using extraction result.
     - Pass query explicitly to providers (search_query arg) and include correlation_id in all logs.
     - If no query available, fall back to minimal entity/venue name.
     - Log at INFO: chosen query, provider, candidate_count; at DEBUG: candidate list and scores.

5. Providers — Accept explicit search_query and remove location hardcoding

   - Files:
     - de_onderbuik_v4/core/services/providers/tavily_provider.py
     - de_onderbuik_v4/core/services/providers/google_kg_provider.py
   - Action:
     - Add optional parameter search_query: Optional[str] to public methods.
     - If provided, use it as-is (no prefixing/forced location additions).
     - Remove any hardcoded location defaults (search for constants or template strings like "Utrecht").
     - Log at INFO: search_query used, response counts, duration_ms; at DEBUG: request payload (safe), rate-limit headers if present.

6. Configuration — Add provider query constraints

   - File: de_onderbuik_v4/core/services/service_config.py
   - Action:
     - Add configuration values for per-provider max token lengths and enable flags, e.g.:
       - KG_MAX_QUERY_TOKENS (default 8), TAVILY_MAX_QUERY_TOKENS (default 12)
       - ENABLE_QUERY_OPTIMIZER (default True)
     - Validate on load; expose via ServiceRegistry if needed.

7. Observability — Structured logs and metrics

   - Files: use existing logging utilities in core/observability/
   - Action:
     - Include correlation_id everywhere.
     - Add metrics: query_optimizer_selected, provider_query_latency_ms, provider_result_count, optimizer_candidate_count.
     - Ensure logs include: extraction_id, chosen_query, provider, constraints, scores (DEBUG), and error context.

8. Tests — Extensive unit and integration coverage (Poetry only)

   - Unit Tests (new):
     - tests/unit/enrichment/test_search_query_optimizer.py
       - generate_candidate_queries: diverse inputs (single-word names, multi-word, non-ASCII, with/without location).
       - score_query/select_queries: enforce token caps, reward distinctiveness, penalize generic/overlong queries.
       - Property tests: resulting queries never exceed configured token cap; never contain hardcoded city defaults.
     - tests/unit/extraction/test_unified_search_strings.py
       - Verify search_strings present/optional; check normalization and brevity.
   - Provider Tests (unit, mocked):
     - tests/unit/services/providers/test_tavily_provider_queries.py
     - tests/unit/services/providers/test_google_kg_provider_queries.py
       - Ensure search_query overrides internal building; no location prefixing; logs emitted.
   - Integration Tests (mock external APIs):
     - tests/integration/test_enrichment_pipeline_queries.py
       - Flow: poster extraction → optimizer → providers; assert correct query consumption, no defaults, global examples.
       - Use sample posters (different cities/countries); verify length and accuracy heuristics.
   - Real Poster E2E Tests (real APIs, reference-checked):
     - Purpose: Validate end-to-end enrichment on real poster images and compare against human-curated reference outputs.
     - Test file: tests/integration/test_real_poster_enrichment.py
     - Inputs (images under version control):
       - tests/example/easy_example.JPG
       - tests/example/ambiguous_address.JPG
       - (Add more posters as needed; keep small for repo hygiene.)
     - Flow per image:
       1. Run extraction → search string optimization → providers (Google KG, Tavily).
       2. Collect entity enrichment output (entity, venue, event details) as normalized JSON.
       3. If no reference exists, write initial snapshot to tests/data/reference/enrichment/<basename>.json.
       4. Compare current output to reference JSON; tests fail on drift until human updates reference intentionally.
     - Human-in-the-loop reference updates:
       - Generate initial references by running with WRITE_REFERENCE=1 to create/refresh snapshots.
       - A maintainer reviews and edits the JSON references manually for correctness.
       - Commit updated references under tests/data/reference/enrichment/.
     - Execution controls:
       - Skip tests if required API keys are not configured (OpenRouter/Tavily/Google as applicable).
       - Automatically parametrize over fixed poster filenames in tests/example/: ["easy_example.JPG", "ambiguous_address.JPG"]. Included when RUN_REAL_POSTER_TESTS=1 (no -k filters).
       - Respect network-off environments by default-skipping unless RUN_REAL_POSTER_TESTS=1 is set.
     - Logging & artifacts:
       - Include correlation_id in all logs; on failure, write the latest output to tests/artifacts/enrichment/<basename>.actual.json for diffing.
       - Log chosen queries, candidates, scores, provider latencies, and result counts.
   - Execution:
     - Run with: `poetry run pytest` and `poetry run pytest --cov`

Coding Directives (must follow SYSTEM_PROMPT.md):

- Functional over OOP; pure functions in optimizer module.
- Epytext docstrings on all public functions; complete type hints.
- Rich, structured logging with correlation_id; no print.
- Small files; keep new module ≤ 300 LOC with clear header.
- No hardcoded dates or locations; derive from inputs only.
- Tests not wrapped in classes; comprehensive, concise, and fast.
- Use only Poetry commands for running tests.

Verification Checklist (to be used before merging):

- [ ] Contract updated with Optional search_strings and documented.
- [ ] unified.py emits search_strings under normal extraction.
- [ ] Optimizer selects provider-specific queries within token caps.
- [ ] Providers accept search_query and do not add location defaults.
- [ ] All hardcoded city/location defaults removed.
- [ ] Logging shows candidates, selection, provider, duration, counts.
- [ ] All unit and integration tests pass via Poetry with target coverage.
- [ ] Performance budget respected (< 5ms optimizer path).

Notes for Agents:

- Start with contracts (core/contracts/extraction.py), then implement optimizer, then wire pipeline and providers.
- Use NAVIGATION_GUIDE.md for file locations and existing patterns; adhere to English-internal processing.
- Keep edits small, focused, and well-documented in file headers.
