# De Onderbuik v2 — Product Vision Document (with v1 Retrospective)

## Executive Summary

De Onderbuik helps people feel their city is alive and waiting for them. The system turns poster images into enriched, readable event pages and presents them in a fast, legible “teletext-style” events board. Users browse choices with a simple UI. A minimal chat agent only answers a single question: what’s happening from now until the upcoming Sunday night (local time).

This document summarizes v1, explains what we learned, and defines the v2 product vision: posters-first ingestion, a synchronous and observable enrichment pipeline, context documents as the canonical source of truth, and a deterministic UI that prioritizes clarity, speed, and low cost.

## V1 Retrospective (Short)

### What worked

- Context-first approach: storing knowledge as narrative documents made enrichment flexible and expressive.
- Poster understanding: multimodal poster extraction provided strong starting data.
- Enrichment: combining web research and provider lookups produced useful context about entities and venues.

### What didn’t work

- Agentic complexity: an open-ended conversational flow made the product harder to use and to build. Users wanted choices, not back-and-forth.
- Operational complexity: too many asynchronous steps and tool chains, making behavior, costs, and performance harder to observe and control.
- UI mismatch: conversation as the primary interface limited scannability and choice-making; a simple board of events fits the task better.

### What we’re keeping vs changing

- Keeping: posters-first ingestion; context documents; pragmatic enrichment; careful cost tracking; strong logging and observability.
- Changing: primary UI from conversation to a teletext-like board; agent limited to weekend-only Q&A; pipeline simplified to synchronous with bounded parallelism; dedup first, enrich once, reuse everywhere.

## Product Vision (v2)

“**A lively city at a glance.**” De Onderbuik v2 shows what’s on, clearly and fast. It transforms posters into enriched event pages and lists them in a teletext-style interface. People can immediately see times, places, and vibes—and choose. A minimal chat assists only with what’s on from now until the upcoming Sunday night, nothing more. The result is confidence and connection: a city that feels welcoming, legible, and ready.

## Core Principles

- Posters-first: posters are the primary source of truth for discovery.
- Context documents: every enriched result becomes a compact narrative document about the entity/event.
- Synchronous pipeline: predictable, observable, and testable, with bounded parallelization (~1 minute typical per poster).
- Cheap dedup: hash and compare before enrichment; enrich once, reuse many times.
- Deterministic UI: choices over conversation. Fast scannability beats open-ended chat.
- Minimal chat: a single bounded task—answer what’s happening between now and the upcoming Sunday 23:59 (local time).
- Cost-aware: aggressive logging and cost tracking per step to stay affordable.
- Respect and privacy: public event info in, respectful presentation out.

## User Personas

### 1. Event Seeker — “Wants to go out tonight”

- Needs: a quick, trustworthy overview of what’s on.
- Pain: scattered information, hard to compare choices.
- Goal: pick something that fits mood, time, and location.

### 2. Poster Uploader / Organizer — “Runs events”

- Needs: upload posters; have them appear quickly and accurately.
- Pain: repetitive data entry; changing details; cost.
- Goal: a fast path from poster to a discoverable event page.

### 3. Curious Resident — “What’s up this week?”

- Needs: a concise from-now-to-Sunday summary.
- Pain: too much noise; too many steps.
- Goal: a one-shot answer covering now → Sunday night.

## Core Features (v2)

1. Poster upload + cheap dedup

   - Compute perceptual hashes; avoid duplicate enrichment.
   - Cache and reuse enriched results across sightings.
   - For photographed posters: run fast OCR to create a text fingerprint (e.g., normalized tokens + n-gram MinHash/SimHash) and deduplicate by content; only enrich if content is novel.

2. Synchronous enrichment pipeline (with bounded parallelism)

   - OCR → entity extraction → multi-source enrichment → formatting.
   - Typical end-to-end time ≈ 1 minute per poster.

3. Context document output

   - A single narrative artifact describing the entity/event, ready to render and reuse.

4. Auto-generated event pages

   - New context documents trigger creation/update of an event UI.
   - Pages show time, location, vibe, and related entities.

5. Teletext-style events board (web)

   - Clean, high-contrast, glanceable list of events with times and locations.
   - Click through to event pages driven by the context document.

6. Minimal chat agent (now → Sunday night)

   - Time window: from current local time until the upcoming Sunday 23:59 (inclusive).
   - No multi-turn planning; no scope creep.

7. Observability and costs
   - Rich logs for each stage with timing and cost.
   - Deterministic retries; clear error surfaces.

## User Experience

- Events Board (teletext-style):
  - Sorted by date/time; high legibility; consistent layout.
  - Filters for day and neighborhood (non-modal, instant).
- Event Page:
  - Title, time window, location, short narrative, links.
  - Related entities derived from the context document.
- Minimal Chat:
  - Input: a “what’s on” query returns events from now until the upcoming Sunday night (local time).
  - Output: a single concise list for that window, with links to event pages.

## Technical Architecture (Overview)

- Input: Poster images from users.
- Dedup: Perceptual hashing of posters/segments plus fast OCR text fingerprinting to detect content-level duplicates from photographed posters; enrich only on novelty.
- OCR and Extraction:
  - OCR provider via OpenRouter-configured models (abstracted naming).
  - Structured extraction of times, locations, names, hints.
  - Two-tier OCR: lightweight OCR to fingerprint for dedup, then full OCR only if content is new.
- Enrichment:
  - Multi-source strategy using existing providers in the codebase (e.g., Tavily, Google Knowledge Graph/Places, Spotify) where relevant.
  - Synchronous orchestration with bounded parallel calls; strong error handling.
- Formatting:
  - Produce a compact, human-readable context document per entity/event.
- Storage and Serving:
  - Persist context documents; index them for the events board.
  - Event pages are generated from these documents.
- Observability and Costing:
  - Rich, structured logs including timings, result sizes, and per-call cost estimates.

## User Journeys (v2)

1. Organizer uploads a poster

   - System deduplicates cheaply → enriches once → publishes an event page.

2. Seeker opens the events board

   - Sees a clear list for today and the upcoming days → clicks event → reads enriched page.

3. Week-window check-in via chat
   - Asks what’s on → receives a concise list for now → upcoming Sunday night, with links to pages.

## Success Metrics

- Time from poster upload to live page: ≈ 1 minute median.
- Dedup hit rate: proportion of posters served from cache.
- Cost per new poster: tightly bounded and tracked.
- Events board latency: fast render under typical load.
- Click-through from board to event pages.
- User satisfaction signals: dwell time on event pages, return visits.

## Security & Privacy

- Public data in; respectful presentation out.
- Minimal user data collection; GDPR-aligned deletion on request.
- API keys and provider access managed via environment config (not stored in code).

## Revenue Considerations

- Advertising on the events board and/or event pages to offset enrichment costs.
- Keep UX clean; ads remain lightweight and respectful.

## Conclusion

De Onderbuik v2 focuses on what matters: show people what’s on, fast—and make it feel like the city is inviting them out. Posters flow through a predictable pipeline into readable, reusable context documents. The interface is a simple, legible events board with event pages that tell a short, meaningful story. A minimal weekend chat rounds it out. The outcome is confidence and connection: fewer steps, more nights out, and a city that feels alive.
