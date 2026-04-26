# Local Pulse — Event Poster Discovery Platform

A single-service platform where users (or CLI agents) submit structured event JSON and a poster image, and the event shows up on the site with venue, schedule, performers, and links. No vision / copywriter / scraper pipeline — users own the content.

## Architecture

### System Overview

Local Pulse runs as a single-service Railway deployment backed by Railway Postgres and Cloudflare R2:

```
   +-------------------+      +----------------------+
   |     frontend      |----->|   Railway Postgres   |
   | Hono + Bun API    |      | schema + app tables  |
   | SolidJS SPA       |      +----------------------+
   | + MCP endpoints   |
   +---------+---------+
             |
             v
   +-------------------+
   | Cloudflare R2     |
   | poster media      |
   +-------------------+

   Auth: Hanko (JWT) for web; CLI tokens for the `localpulse` CLI.
```

### Services

**Frontend service** (`services/public-runtime/` + `services/backend/`)
- SolidJS SPA in `services/public-runtime/`.
- Hono-on-Bun API in `services/backend/` serving `/api/*`, `/mcp`, `/api/v1/*`, SEO/static routes — all inside the same container.
- Applies startup migrations on boot.
- Runs `PublishService` synchronously inside the publish request handler — there is no separate enrichment worker.

### Key Features

- **CLI-first ingestion**: `localpulse events publish event.json poster.jpg` (or `localpulse drafts create ...` for draft-only) or the webapp's Create-draft form.
- **Structured deduplication**: metadata-first SQL matching before insert.
- **Read-only MCP**: `search.events`, `events.get_summary`, `events.get_detail` tools over `/mcp`.
- **SEO-first rendering**: canonical event URLs, JSON-LD, sitemap.xml, robots.txt.
- **Venue enrichment on demand**: Google Places autocomplete for address/phone/maps URL only when requested by the draft author.

## Quick Start

### Prerequisites

- Bun 1.3+
- Docker Desktop (for local Postgres + MinIO)
- Optional API keys in `.env` (e.g. `GOOGLE_PLACES_API_KEY`)

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd local_pulse

# Install dependencies (workspace install at repo root)
bun install

# Set up environment variables
cp .env.example .env
# Edit .env and add your API keys (see Environment Variables section)
```

### Environment Variables

Create a `.env` file in the project root (copy from `.env.example`).

```bash
GOOGLE_PLACES_API_KEY=your_google_places_key

# Optional local overrides when not using docker-compose managed services
DATABASE_URL=postgresql://localhost:5432/local_pulse
SITE_URL=http://localhost:8080
```

Production-only values such as `DATABASE_URL`, `R2_*`, `HANKO_*`, and `SENTRY_DSN` are set in Railway, not committed to the repo.

## Usage Guide

### Publish Flow

```
localpulse events publish event.json poster.jpg    (or the webapp Create-draft form)
        |
        v
+---------------------------+
|  POST /api/drafts         |  Validate JSON against the Zod contract
|  POST /api/drafts/media   |  Upload poster + media to R2 / MinIO
|  POST /api/drafts/{id}/publish
+------------+--------------+
             |
             v
+---------------------------+
|  PublishService           |  Metadata-first dedupe → insert event +
|  (synchronous, in-request)|  poster + poster_media + search_blob
+------------+--------------+
             |
             v
+---------------------------+
|  Event page               |  Canonical URL returned to the caller
|  (SolidJS SPA + SEO HTML) |
+---------------------------+
```

### Deduplication Behavior

- **Duplicate events**: Detected via structured metadata matching (title, datetime range, venue) before insert — caller receives `409 Conflict` with the canonical URL of the existing event.
- **Content-hash collisions**: The poster bytes are hashed; repeated uploads of the exact same image reuse the existing row.

## Deployment

Production runs on Railway with a single app service:

- `frontend`: public runtime, SPA, ingestion APIs, MCP. Applies startup migrations on boot and runs `PublishService` synchronously in the request handler.

Dockerfiles live in `platform/infra/deploy/dockerfiles/`. `railway.toml` owns shared checked-in defaults only. Per-service Dockerfile paths, watch patterns, start commands, domains, and HTTP health checks are managed on Railway and should be changed with Railway CLI.

### Canonical Release Path

```bash
./platform/infra/scripts/deploy.sh "<summary>"
```

### Live Config Management

```bash
# Inspect live service config
railway environment config --json

# Update per-service config
railway environment edit --service-config frontend build.dockerfilePath platform/infra/deploy/dockerfiles/Dockerfile.backend

# Manage secrets
railway variable list --service <service> --json
railway variable set KEY=value --service <service>
```

### Validation and Rollback

Validate a release after each deploy:

- `railway service status --all --json`
- `railway logs --service frontend --lines 200 --json`
- `curl https://localpulse.nl/health`

Rollback is service-scoped:

```bash
railway deployment list --service <service> --limit 10 --json
railway redeploy --service <service> --yes
```

### Security

All sensitive credentials are configured as environment variables in Railway:

- `DATABASE_URL`: Railway Postgres connection string
- `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`, `R2_PUBLIC_URL`
- `GOOGLE_PLACES_API_KEY`: Google Places API key
- `SENTRY_DSN`

## API Endpoints

### Public read surface

**POST** `/api/events/search` — hybrid FTS + trigram search over events.
**GET** `/api/events/:poster_id` — event detail by poster id.
**GET** `/api/events/:slug` — event detail by canonical slug.
**POST** `/api/events/batch` — batch detail fetch by poster ids.

### Drafts / publish surface (auth required)

**POST** `/api/drafts` — create a draft from structured event JSON.
**POST** `/api/drafts/:id/media` — attach poster + media.
**POST** `/api/drafts/:id/publish` — run `PublishService` (dedupe + insert).

### MCP

**GET/POST** `/mcp` — JSON-RPC transport. Tools: `localpulse.search.events`, `localpulse.events.get_summary`, `localpulse.events.get_detail`.

### Health

**GET** `/health` — liveness + DB probe.
**GET** `/api/v1/health` — legacy alias.

## Development

### Running the Stack Locally

**Prerequisites:**

- Bun 1.3+
- Docker Desktop (for local Postgres + MinIO)
- Optional API keys in `.env` such as `GOOGLE_PLACES_API_KEY`

**Start the full local web stack:**

```bash
./scripts/local/start.sh
```

This script starts:

- local Postgres on `localhost:55432` by default
- local MinIO on `localhost:9000`
- the Bun backend on `localhost:8080` (applies startup migrations on boot)
- Vite dev server on `localhost:3000`

If `55432` is already in use, the script will automatically try `55433` and `55434`. You can also override the database port explicitly with `LOCAL_POSTGRES_PORT=<port> ./scripts/local/start.sh`.

**Access the application:**

- Frontend SPA: http://localhost:3000
- API endpoints: http://localhost:8080/api/*
- Health check: http://localhost:8080/health

To stop the app processes, press `Ctrl+C`. To stop local infra too, run:

```bash
docker compose down
```

### Frontend Features

- Poster images from Cloudflare R2
- Reactive UI with SolidJS signals and stores
- Client-side routing with lazy-loaded pages
- Spotify, SoundCloud, YouTube embeds when provided by the draft author
- Venue details with location data
- Responsive design (mobile, tablet, desktop)
- Hanko-backed auth flows
- Like/unlike functionality for authenticated users

### Authentication

- **Web**: Hanko-hosted auth; the backend verifies Hanko JWTs via remote JWKS.
- **CLI + MCP**: `lp_cli_*` / `lp_mcp_*` tokens are verified against the `mcp_api_tokens` table (SHA-256 secret lookup).
- **Local dev**: set `LOCAL_MODE=true` and `AUTH_BYPASS=true` in `.env` for a dev user.

Configure Hanko-related values in Railway for production and in `.env` only when needed for local integration work.

### Running Tests

```bash
# Backend tests
cd services/backend && bun test

# Frontend tests + coverage
cd services/public-runtime && bun run test:coverage

# CLI tests
cd packages/lp-cli && bun test

# Everything (runs frontend coverage)
bun run tests
```

### Code Quality

- **Type safety end-to-end**: shared Zod schemas in `libs/api-contracts/` cross every runtime boundary (backend, SPA, CLI).
- **Single-runtime stack**: Bun + TypeScript everywhere. No dual-runtime or cross-language boundaries.
- **No hidden enrichment**: publish is narrow and synchronous — validate → dedupe → insert → return URL.
- **Secrets from env only**: all credentials via Railway variables; nothing baked into images.

### Architecture Principles

- **Reuse first**: typed contracts in `libs/api-contracts/`; workspace deps keep the frontend, backend, and CLI aligned.
- **Single responsibility**: routes, services, db queries live in discrete modules under `services/backend/src/`.
- **Fail-fast**: errors crash loudly; Sentry is wired up in production.
- **Cloud-Native**: containerised deployment on Railway, one image for the whole stack.

## Project Structure

```
local_pulse/
├── services/public-runtime/                 # SolidJS SPA + design system
├── services/public-runtime/src/design-system/  # Tokens, primitives, fonts, CSS
├── services/backend/                        # Hono + Bun API, migrations, publish pipeline
├── packages/lp-cli/                         # `localpulse` CLI + shared docs module
├── libs/api-contracts/                      # Zod schemas + shared types (workspace package)
├── platform/database/postgres/migrations/   # Canonical SQL migrations
├── platform/infra/deploy/dockerfiles/       # Railway build images (backend + pgbackup)
├── scripts/                                 # Utility scripts (local dev, deploy, ops)
├── tests/visual/                            # Playwright visual regression specs
└── storage/                                 # Local poster storage (dev only)
```

## Database Schema

### `posters` table

- Core poster metadata (file path, content hash, poster_text)
- Lifecycle status column (`status`, `enriched_at`) — set synchronously by `PublishService` at publish time; the legacy enrichment-worker pipeline that populated these asynchronously was removed in WP-14.
- Structured dedupe hints + content hash used by `StructuredDedupeService`

### `events` table

- Event information
- Schedule, location, performers
- Pricing information

## Publish Path

- **Synchronous, in-request**: `POST /api/drafts/{id}/publish` runs `PublishService` inline — validate JSON → metadata-first dedupe → insert event + poster + poster_media + search_blob → return event URL. There is no separate enrichment, vision, or queue worker.
- **Structured deduplication**: `StructuredDedupeService` matches against existing events using metadata + content hashes before any insert.
- **Editorial discipline lives in the CLI**: `localpulse drafts lint` (offline) and `localpulse events publish` (audit-blocking) gate event quality before anything reaches the public index.

## Monitoring

Use Railway CLI for routine inspection and the Railway dashboard for visual history:

- `railway service status --all --json`
- `railway logs --service frontend --lines 200 --json`

## Contributing

1. Follow coding standards in project rules
2. Write comprehensive tests for new features
3. Update documentation for API changes
4. Ensure no hardcoded credentials
5. Test both locally and in cloud before merging

## License

MIT License - see LICENSE file for details.
