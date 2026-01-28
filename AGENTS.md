# Agent Notes for Local Pulse

## Repo overview
- Local Pulse is an event poster ingestion/analysis platform; core services live in `apps/ingestion`, `apps/model_service`, `apps/enrichment`, and the user-facing app in `apps/frontend`.
- README documents the pipeline flow (ingestion -> model_service -> enrichment -> frontend) and that the frontend pairs a FastAPI JSON API with a SolidJS SPA.
- All observed issues from coding agent are located at docs/observed-coding-agent-issues.md. Use that doc to avoid repeating behaviours and issues.
- VERY VERY IMPORTANT: We do not want to hardcode specificity in this infra. The idea is that we are building a general-purpose infra, not specific to any language, event type, location, etc. Whatever we build must be applicable anywhere, for any type of event. Therefore, do not hardcode logic that is too specific. For anything that is just impossible to work around: LLM Agents are a perfect match. For this, look at how we've handled working around specificity in our various prompts: We choose to anonymise, sanitise our prompts and infra such that our business logic is not bound to one particular city, language, state, event type, or whatever it may be.

# Changes outside current work/task
- If you notice changes outside your current work: ignore them. That's an adjacent agent or the user/dev working on changes.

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
- The repo pins Python 3.14 via `.python-version` so `uv run` defaults to 3.14.
- Deploy Dockerfiles and deploy scripts currently target Python 3.11 base images (including `base:python-3.11` and model_service), and `scripts/local/start.sh` probes python3.14/3.12/3.11/3.10.
- Local model service default is `http://localhost:8082` (`scripts/local/start.sh` exports `MODEL_SERVICE_URL`; embedding service logs when missing).
- `scripts/local/start.sh` prefers the `.python-version` value when present; otherwise it selects the first available Python in its probe list (python3.14, then 3.12/3.11/3.10) and sets `UV_PYTHON`.

## Frontend tests
- Frontend app lives in `apps/frontend`; run Vitest via `cd apps/frontend && bun run test:coverage`.

## Repo-wide tests
- Full suite: `UV_PROJECT_ENVIRONMENT=.venv bun run tests` (runs `uv run pytest` then `cd apps/frontend && bun run test:coverage`).

## Admin analytics deploy
- Admin analytics Cloud Run deploy is via `deploy/scripts/admin_analytics.sh` (preflight: `./deploy/scripts/preflight.sh --admin-analytics`) and requires Secret Manager entries plus Sentry/GA4/Billing env vars.

## Deploy layout
- Deployment assets are grouped under `deploy/`: scripts in `deploy/scripts/`, Dockerfiles in `deploy/dockerfiles/`, and guides in `deploy/guides/`.

## Docs
- `docs/` is gitignored; new files under `docs/specs/` won't appear in git status unless unignored.

## Frontend analytics + CSP
- Frontend CSP is set in `apps/frontend/main.py`; allowlisting new external scripts (e.g., GA4 `googletagmanager.com`) or beacons (e.g., `google-analytics.com`) must be added to `script-src`/`connect-src`.
- GA4 measurement ID is hardcoded in `apps/frontend/src/lib/ga4.ts` (`GA_TAG_ID`), not env-configurable.

## URL validation (SSRF safety)
- `apps/shared/url_validator.py` blocks private IPs/metadata hosts; `ALLOW_LOCAL_URLS` is honored only in non-Cloud Run environments (ignored in Cloud Run).

## Agentic gateway
- `apps/agentic_gateway/` contains a self-contained agentic ingestion path; entrypoint is the FastAPI service at `apps/agentic_gateway/main.py` (`/api/agentic/ingest`).
- Agentic gateway Python code is organized as `gateway/` (ops + helpers), `storage/` (DB pools/stores), `models/` (schemas), and `util/` (shared helpers).
- Schema changes in core ingestion/enrichment DB tables must be reflected in `apps/agentic_gateway/models/schemas.py` to keep agentic apply/create payloads aligned.
- Agentic prepare can call `python -m apps.agentic_gateway.cli enrich-entities` to add Spotify/SoundCloud data without DB writes.
- `python -m apps.agentic_gateway.cli enrich-entities` supports `--use-db-cache` to opt into DB-backed entity_cache when a database URL is available.
- Context docs can be built from `apps/pipeline/enrichment/context/context_document.py` using poster_text, vision_context, events, entities, and optional website/ticketing/event_page content inputs.
- Static model-service only exposes `/embed` (no QR decode); ingestion pipeline sets `qr_url=None` in `apps/ingestion/core/combined_processor.py`.
- Static pre-enrichment builds `context_document` via `scrape_and_synthesize_websites` (summary + structured_content) before vision analysis in `apps/pipeline/enrichment/pre_enrichment.py`.
- Deep enrichment registers non-music providers by default (Instagram, EventPlatform, WebsiteMetadata, Wikipedia) plus Spotify/SoundCloud if credentials are set (`apps/pipeline/enrichment/deep_enrichment.py`).
- Agentic gateway scraping is batch-only via `scrape-websites` to mirror static pre-enrichment behavior.
- Agentic gateway README is now extension-first; legacy CLI is marked deprecated in favor of `/api/agentic/ingest`.
- Ingestion service `/upload` accepts user input fields (`user_provided_urls`, `ticketing_url`, `location_hint`, `venue_place_id`, `extra_context`) via multipart form and applies per-user upload quotas for all users.
- Ingestion `/upload` accepts `draft_id` to update `poster_drafts.status` (`processing` → `ready`/`failed`), and drafts become ready when poster status is `compiled` or `enriched` (`DRAFT_READY_POSTER_STATUSES`); upload quotas apply to all users (no allowlist bypass).
- Ingestion `/upload` supports optional `primary_media_type`, `media_files`, `media_types`, and `media_order` for multi-media uploads; agentic ingest currently sends only a single image.
- Legacy agentic gateway CLI only provides helper utilities (scrape/context/validate/enrich/metrics); direct DB create/apply flows are removed in favor of `/api/agentic/ingest`.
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
- Run artifacts store **redacted** Instagram metadata (URLs + counts) rather than raw captions/mentions.
- Agentic gateway `/api/agentic/ingest` now auto-creates drafts via the frontend `/api/drafts` API when `draft_id` is missing and patches draft metadata with `poster_id` + `run_id` after upload.
- Agentic gateway rate limits are enforced in-memory per user (`ingest_rate_limit_per_minute`, `status_rate_limit_per_minute`) via `apps/agentic_gateway/api/rate_limiter.py`.
- Chrome extension MVP lives in `apps/agentic_gateway/chrome_extension/` (manifest + background/content/popup/options) and uses `/?upload=1&draftId=` deep-links to open the upload modal for review.
- Extension options include a dev-only DOM snapshot logging toggle; content script stores redacted HTML snapshots in `chrome.storage.local` for selector debugging.
- Agentic gateway emits `artifact_written` events in `.agentic_runs/<run_id>/events.jsonl` whenever run artifacts are saved (ingest_request, search_candidates, inputs, etc.).
- Agentic gateway scraping now prefers Exa contents only; OpenRouter-based scraping is disabled, and Spotify/SoundCloud enrichment is opt-in via explicit provider lists.
- Agentic gateway run events stream via SSE at `/api/agentic/runs/{run_id}/events`, and the extension popup uses a fetch-based SSE client with auth headers to update progress.
- Extension manual mode now creates a draft and uploads media via the frontend draft APIs before opening the upload modal (`/?upload=1&draftId=`).
- Agentic ingest responses include `idempotency_hit` to allow extension UI to show “already ingested” status.
- Debug bundles for run artifacts are available locally at `/api/agentic/runs/{run_id}/debug-bundle` (disabled in production).
- Agent runtime scaffold lives in `apps/agentic_gateway/agent` with a pi-agent-core tool registry that shells out to new CLI helpers (`search-exa`, `rank-candidates`, `build-inputs`).
- Pi agent runs against OpenRouter using `OPENROUTER_LOCAL_AGENT_KEY` (model `moonshotai/kimi-k2.5`) and requires a local pi-ai patch (`apps/agentic_gateway/agent/scripts/patch-pi-ai.js` via postinstall) to inject `reasoning_content` for tool calls.
- `/api/agentic/ingest` now invokes the pi agent runner via `apps/agentic_gateway/gateway/pi_orchestrator.py`, which writes `pi_events.jsonl` and `inputs.json` artifacts and streams pi events alongside run events.
- Pi agent STATUS log lines are written to `.agentic_runs/<run_id>/pi_log.jsonl` and also appended as `agent_log_line` entries in `pi_events.jsonl`.
- `scripts/local/start_extension.sh` starts the agentic gateway API and streams prettified pi logs from `.agentic_runs/*/pi_events.jsonl` using `scripts/local/stream_pi_logs.py`.
- Agentic vision tool now lives in `apps/agentic_gateway/gateway/vision_tool.py` and calls OpenRouter directly using `OPENROUTER_LOCAL_AGENT_KEY` with the same model as the pi agent (`pi_model`) and the shared prompt template copied into `apps/agentic_gateway/prompts/vision_prompt*.py`.
- Agentic vision integration test (`tests/agentic_gateway/test_vision_tool_integration.py`) is gated by `RUN_AGENTIC_VISION_INTEGRATION=1` and `OPENROUTER_LOCAL_AGENT_KEY` (skips otherwise).
- Agentic run events can also be streamed over websocket at `/api/agentic/runs/{run_id}/events/ws` (token query param supported).

## Admin analytics auth
- Admin analytics frontend auth state is managed in `apps/admin_platform/src/stores/adminAuth.ts` and pulls config from `/api/auth/config`.
