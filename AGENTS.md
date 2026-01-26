# Agent Notes for Local Pulse

## Repo overview
- Local Pulse is an event poster ingestion/analysis platform; core services live in `apps/ingestion`, `apps/model_service`, `apps/enrichment`, and the user-facing app in `apps/frontend`.
- README documents the pipeline flow (ingestion -> model_service -> enrichment -> frontend) and that the frontend pairs a FastAPI JSON API with a SolidJS SPA.
- All observed issues from coding agent are located at docs/observed-coding-agent-issues.md. Use that doc to avoid repeating behaviours and issues.

## Devcontainer networking
- Inside the devcontainer, `localhost` refers to the container, not the host machine.
- To access host services (e.g., dev servers running on the host), use `host.docker.internal` instead of `localhost`.
- Example: `http://host.docker.internal:3100` for the admin frontend, `http://host.docker.internal:8002` for the admin API.
- Vite configs have `allowedHosts: ['host.docker.internal']` to permit browser access from within the container.

## Git hooks
- pre-commit is no longer used in this repo. Use `prek` with the existing `.pre-commit-config.yaml`.
- Install hooks with `uv run prek install -f` (especially if pre-commit hooks were installed previously).
- Run hooks with `uv run prek run --all-files` or `uv run prek run --files <paths>`.
- If `uv run` cannot write `.venv-container` due to permissions, set `UV_PROJECT_ENVIRONMENT=.venv`.

## Python tooling
- The repo pins Python 3.12 via `.python-version` so `uv run` defaults to 3.12.
- Deploy Dockerfiles and deploy scripts currently target Python 3.11 base images (including `base:python-3.11` and model_service), and `scripts/local/start.sh` only probes python3.12/3.11/3.10.
- Local model service default is `http://localhost:8082` (`scripts/local/start.sh` exports `MODEL_SERVICE_URL`; embedding service logs when missing).

# Changes outside current work/task
- If you notice changes outside your current work: ignore them. That's an adjacent agent or the user/dev working on changes.

## Frontend tests
- Frontend app lives in `apps/frontend`; run Vitest via `cd apps/frontend && bun run test:coverage`.

## Repo-wide tests
- Full suite: `UV_PROJECT_ENVIRONMENT=.venv bun run tests` (runs `uv run pytest` then `cd apps/frontend && bun run test:coverage`).

## Admin analytics deploy
- Admin analytics Cloud Run deploy is via `deploy/admin_analytics.sh` (preflight: `./deploy/preflight.sh --admin-analytics`) and requires Secret Manager entries plus Sentry/GA4/Billing env vars.

## Docs
- `docs/` is gitignored; new files under `docs/specs/` won't appear in git status unless unignored.

## Frontend analytics + CSP
- Frontend CSP is set in `apps/frontend/main.py`; allowlisting new external scripts (e.g., GA4 `googletagmanager.com`) or beacons (e.g., `google-analytics.com`) must be added to `script-src`/`connect-src`.
- GA4 measurement ID is hardcoded in `apps/frontend/src/lib/ga4.ts` (`GA_TAG_ID`), not env-configurable.

## URL validation (SSRF safety)
- `apps/shared/url_validator.py` blocks private IPs/metadata hosts; `ALLOW_LOCAL_URLS` is honored only in non-Cloud Run environments (ignored in Cloud Run).

## Agentic gateway (admin-only)
- `apps/agentic_gateway/` contains a self-contained agentic ingestion path; entrypoint is `python -m apps.agentic_gateway.cli` (create-poster/apply/scrape-websites/build-context/update-context/validate-pulse/enrich-entities/event-types).
- Agentic gateway Python code is organized as `gateway/` (ops + helpers), `storage/` (DB pools/stores), `models/` (schemas), and `util/` (shared helpers).
- Schema changes in core ingestion/enrichment DB tables must be reflected in `apps/agentic_gateway/models/schemas.py` to keep agentic apply/create payloads aligned.
- Local runner lives in `apps/agentic_gateway/agent` and runs `bun run ingest -- <poster.jpg>` with outputs under `.agentic_runs/<poster_id>`.
- Approval-gated flow uses `bun run ingest:prepare -- <poster.jpg>` (Codex CLI orchestrates, no DB writes) and `bun run ingest:apply -- <run_id> --db local|prod`; `bun run watch:incoming` auto-prepares new files from `incoming/`.
- `watch:incoming` auto-loads the repo root `.env` if present before spawning `ingest:prepare`.
- Agentic prepare can call `python -m apps.agentic_gateway.cli enrich-entities` to add Spotify/SoundCloud data without DB writes.
- Agentic CLI supports optional metadata flags: `--user-urls`, `--location-hint`, `--extra-context`, `--ticketing-url`, `--venue-place-id` (both `bun run ingest` and `ingest:prepare`).
- `python -m apps.agentic_gateway.cli enrich-entities` supports `--use-db-cache` to opt into DB-backed entity_cache when a database URL is available.
- Codex CLI defaults for prepare: `CODEX_MODEL=gpt-5.2` and `CODEX_REASONING_EFFORT=low` (override via env).
- Context docs can be built from `apps/pipeline/enrichment/context/context_document.py` using poster_text, vision_context, events, entities, and optional website/ticketing/event_page content inputs.
- Static model-service only exposes `/embed` (no QR decode); ingestion pipeline sets `qr_url=None` in `apps/ingestion/core/combined_processor.py`.
- Static pre-enrichment builds `context_document` via `scrape_and_synthesize_websites` (summary + structured_content) before vision analysis in `apps/pipeline/enrichment/pre_enrichment.py`.
- Deep enrichment registers non-music providers by default (Instagram, EventPlatform, WebsiteMetadata, Wikipedia) plus Spotify/SoundCloud if credentials are set (`apps/pipeline/enrichment/deep_enrichment.py`).
- Agentic gateway scraping is batch-only via `scrape-websites` to mirror static pre-enrichment behavior.
- Agentic gateway README currently describes an admin-only flow that writes directly to the DB (bypassing the static pipeline) via the Python CLI and a TS Gemini-based agent runner; Takopi notes live in `apps/agentic_gateway/docs/takopi.md`.
- Agentic gateway agent runner uses `@google/genai` in `apps/agentic_gateway/agent/src/lib/gemini.ts` and runs `ingest`/`ingest:prepare` scripts that call the custom `runAgenticPipeline` loop.
- Ingestion service `/upload` accepts user input fields (`user_provided_urls`, `ticketing_url`, `location_hint`, `venue_place_id`, `extra_context`) via multipart form and applies per-user upload quotas with an admin allowlist bypass.
- Ingestion `/upload` accepts `draft_id` to update `poster_drafts.status` (`processing` → `ready`/`failed`), and drafts become ready when poster status is `compiled` or `enriched` (`DRAFT_READY_POSTER_STATUSES`); upload quotas apply to all users (no allowlist bypass).
- Agentic `create_poster` reuses ingestion core components (DuplicateChecker, EmbeddingService, PosterRepository, StorageWriter) to write posters directly, which will need refactoring to route through `/upload` for static pipeline parity.
- Agentic search utilities live in `apps/agentic_gateway/search` (Exa client, query builders, ranking/evidence), and `/upload` payload synthesis is in `apps/agentic_gateway/gateway/input_mapping.py`.
- `apps/agentic_gateway/gateway/scrape_websites.py` falls back to Exa Contents when OpenRouter credentials are missing or a batch scrape fails.
- Exa search metrics events (units + estimated cost) are appended to `.agentic_runs/<run_id>/events.jsonl` via `apps/agentic_gateway/search/metrics.py`.
- Run completion appends a `run_completed` event with duration and aggregated search metrics in `apps/agentic_gateway/api/run_registry.py`.
- Run-level metrics summary is stored in `.agentic_runs/<run_id>/run_metrics.json`.
- Agentic ingest accepts `search_overrides` JSON (optional) to tune Exa search/contents per run.
- Agentic input orchestration lives in `apps/agentic_gateway/gateway/agentic_input_service.py` and writes search_candidates + inputs artifacts.
- `apps/agentic_gateway/gateway/context_builder.py` maps extension metadata into SearchContext for agentic runs.
- `python -m apps.agentic_gateway.cli aggregate-run-metrics --date YYYY-MM-DD` writes daily run metrics summaries to `docs/agentic_gateway_metrics/`.
- Agentic run artifacts may include `invalid_urls.json` and `input_url_validation_failed` events when input URL validation drops unsafe URLs.
- Agentic gateway `/api/agentic/ingest` now auto-creates drafts via the frontend `/api/drafts` API when `draft_id` is missing and patches draft metadata with `poster_id` + `run_id` after upload.

## Admin analytics auth
- Admin analytics frontend auth state is managed in `apps/admin_platform/src/stores/adminAuth.ts` and pulls config from `/api/auth/config`.
- Takopi integration notes live in `apps/agentic_gateway/docs/takopi.md`.
