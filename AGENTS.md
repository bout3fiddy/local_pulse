# Local Pulse Agent Router

## CLI teaches editorial discipline

- The `localpulse` CLI is the single surface where editorial discipline lives now that the copywriter/enrichment pipeline is removed. It exposes a JSON Schema for the input contract (`localpulse drafts schema`), an offline schema + audit linter (`localpulse drafts lint`), a stricter audit that runs before every draft write, and a post-create / post-publish summary card. Each audit finding ships an `inline_rule` and `charter_anchor` so the violated rule is self-teaching at the failure site; the canonical charter prose lives on the `/dev` devdocs page. Publish audit blocks; drafts create warns.
- Do **not** reintroduce the deleted copywriter agent or any model-driven enrichment pipeline.
- The charter, audit rules, and draft-authoring workflow live in `packages/lp-cli/AGENTS.md`. Route any CLI-ergonomics, copy-quality, audit, or draft-template task there.
- Time rendering is venue-local (`Europe/Amsterdam`) across the frontend; embed rendering is shared between live event view and draft edit view. Route any time-format or embed-rendering task to `services/public-runtime/AGENTS.md`.

## Repo scope

- Local Pulse is an event-poster discovery platform. Users (or CLI agents) supply structured event JSON; there is no vision/copywriter/scraper/ABSURD enrichment pipeline.
- Core domains: unified public runtime (SolidJS SPA in `services/public-runtime`), TypeScript backend on Hono + Bun (`services/backend`) that serves `/api/*`, `/mcp`, `/api/v1/*` and applies startup migrations, CLI (`packages/lp-cli`), shared API contracts (`libs/api-contracts`), and infrastructure (`platform/infra`). The repo is fully TypeScript — the prior Python runtime and its test suite were deleted in WP-14.
- Design-system tokens, primitives, hooks, utilities, fonts, and component CSS live under `services/public-runtime/src/design-system/` (co-located with the only consumer). If a second frontend service ever appears, extract to `libs/` then — not before.
- Canonical font assets live under `services/public-runtime/src/design-system/assets/fonts`; runtime styles reference that source of truth via `src/design-system/tokens/fonts.css`.
- MCP is read-only. Event submission goes through the `localpulse` CLI (`localpulse events publish event.json poster.jpg`, or `localpulse drafts create event.json poster.jpg` for draft-only) or the webapp Create-draft form. Both paths POST to `/api/drafts/{id}/publish`, which runs `PublishService` synchronously (metadata-first dedupe + insert).

## Critical guardrails

- **CLI ↔ devdocs share one source of truth.** Structured CLI metadata lives in `packages/lp-cli/src/docs/` (commands, flags, schema, audit checks, exit codes, env vars, CLI version). The editorial charter lives in `packages/lp-cli/src/guides/draft-quality.md`. `localpulse --help`, the `/dev` devdocs page, and the "Copy Reference" payload all render from those files. **Any change to a CLI flag, subcommand, exit code, schema field, or charter section MUST flow through `packages/lp-cli/src/docs/` or `draft-quality.md` — never through `services/public-runtime/src/content/devdocs/*` or through `packages/lp-cli/src/help.ts`** (which is a thin renderer). The devdocs page is part of the CLI's shipping surface; a CLI change without the matching docs render is incomplete.
- **CLI version is load-bearing.** `packages/lp-cli/package.json#version` is the sole version source, surfaced on `/dev` via `CLI_VERSION` (imported from `@localpulse/cli/docs`). Bump it in the same commit that changes CLI behavior.
- Keep this root file concise; put deep domain guidance in scoped `AGENTS.md` files and `.agents/repo-context/*`.
- Do not hardcode location/language/event-specific business logic; keep behavior general-purpose and model-driven where needed.
- Entity vocabulary (`entity_type`, `event_role`, performer taxonomies) is strictly free-form. Never hardcode allowlists, suggestion maps, or normalization of user-chosen classifications — pattern-matching on entity values is a bug. Validation stays structural (required fields, length limits), never semantic.
- Dedupe is metadata-first in ingestion (`StructuredDedupeService`); do not reintroduce model-service or embedding-runtime dependencies.
- Runtime topology is **one** app container (`frontend` Railway service backed by `Dockerfile.backend`). The legacy `queue-worker` / `enrichment-worker` was decommissioned in Phase 4 of the "remove enrichment pipeline" refactor. Do not reintroduce a separate enrichment service — `PublishService` runs synchronously inside the backend container.
- Do not reintroduce vision/copywriter/scrapers/entity-enrichment/ABSURD code. The publish path is intentionally narrow: validate user JSON → dedupe → insert → search blob → return event URL.
- Boundary rule: cross-runtime contracts (Zod schemas, shared types, data files) live in `libs/api-contracts/`; `services/*` and `packages/*` depend on it as a workspace package. Do not inline duplicate types across runtimes.
- MCP clients must target the production endpoint `https://localpulse.nl/mcp`; there is no staging environment. Legacy `mcp-service-*.run.app` URLs are retired.
- Ignore unrelated working tree changes outside the current task.
- Observability execution routing lives in `.agents/skills/observability-cli/SKILL.md`; concise install/policy/fallback docs live under `.agents/observability/`. Do not add new observability docs under `.agents/repo-context/`.
- Broad production status asks such as "full infra report", "how is prod", "give me a production update", or "what changed in production" route to `.agents/skills/observability-cli/SKILL.md` first. Do not require the user to spell out the workflow.
- The repo-local `lp-obs` production workflow currently depends on local `sentry-cli` availability and Railway CLI command compatibility; missing `sentry-cli` or newer Railway CLI syntax can make `report infra`, `railway deploys`, and `railway logs` return partial/unavailable results.
- For production observability, do not trust an ambient `DATABASE_URL` by default. Anchor Postgres access to the Railway production database first, then use a direct `DATABASE_URL` only after it is validated against the Local Pulse app tables.
- Use `bun` for every JS/TS workflow (install, test, typecheck, build). The only remaining Python in the repo is `.devcontainer/post_install.py` and `platform/infra/scripts/pg_backup_r2.py` (pg-backup Railway service); no application Python runs in production.
- Use `prek` (not `pre-commit`) for hooks: `prek run --files <paths>`.
- Run only relevant quality gates and affected tests; do not run full-repo hooks/tests unless needed.
- `docs/` is currently git-ignored; treat `docs/specs/*` as local working notes unless paths are explicitly unignored.
- Disposable auth-debug mailbox credentials live under `.local/auth-mailboxes/` and must remain git-ignored.
- Use `apply_patch` for direct patch-style edits.
- When planning docs or workpackages reference home-scoped skills, use `~/.agents/skills/...` paths; do not point them at `~/.codex/skills/...`.
- When the user asks to release or deploy latest changes, route to `platform/infra/AGENTS.md` and use `./platform/infra/scripts/deploy.sh`. Any branch can be deployed to production — do not require merging to `main` first.
- docs/ is git-ignored on purpose.
- Backend error messages must be specific and actionable. See `services/backend/AGENTS.md` § Error message discipline. The drift test enforces; do not ship placeholder `"Failed to X"` / `"Internal server error"` / `"Not authenticated"` strings.

## Task router

- Frontend/UI/SEO/MCP docs page: `services/public-runtime/AGENTS.md`
- TS backend (Hono + Bun) — `/api/*`, `/mcp`, `/api/v1/*`, publish pipeline, migrations runner: `services/backend/AGENTS.md`
- Design system (tokens, primitives, hooks, fonts, CSS): `services/public-runtime/src/design-system/AGENTS.md`
- API contracts (Zod schemas, shared types, data files): `libs/api-contracts/`
- Infra/deploy/release workflow only: `platform/infra/AGENTS.md`
- Observability and production status: start at `.agents/skills/observability-cli/SKILL.md`; use `.agents/observability/index.md` for concise policy and `.agents/observability/provider-fallbacks.md` only when the CLI marks a section unavailable, sampled, contradictory, or too coarse.
- CLI (`localpulse`) — usage, API targeting, auth, versioning: `packages/lp-cli/AGENTS.md`
- Repo-wide deep context: `.agents/repo-context/index.md`

## Canonical commands

- Frontend tests: `cd services/public-runtime && bun run test:coverage`
- Backend tests: `cd services/backend && bun test`
- CLI tests: `cd packages/lp-cli && bun test`
- Repo tests: `bun run tests`
- Typecheck: `bun run typecheck` (frontend) / `cd services/backend && bun run typecheck`
- Hooks: `prek run --files <paths>` (or `--all-files` only when required)

## Production database

- Railway service **Postgres-DMF1** (`railway connect Postgres-DMF1` or use `DATABASE_PUBLIC_URL` from its variables).
- Contains app tables (`events`, `posters`, `mcp_*`, `user_profiles`, etc.) and analytics rollups (`analytics_*`). The legacy `enrichment_*` and `vision_analysis` tables were dropped in Phase 6 of the "remove enrichment pipeline" refactor.
- `reviewer_feedback` table stores in-app review-mode feedback: click coordinates, element selector/text, comment, user email, page URL. Query it to see outstanding UI feedback.

## Workflows

### "Fresh LOC analysis"

When the user asks for a **fresh LOC analysis**, run a parallel per-domain line count of all source files (excluding tests, node_modules, dist, build artefacts) and report a table with these columns: **Domain | LOC | Subdirectory breakdown**.

Domains to count:
- **Webapp**: `services/public-runtime/src/` (*.ts, *.tsx, *.css, *.html) + root config files — break down by `pages/`, `components/`, `lib/`, `hooks/`, `utils/`, `stores/`, `styles/`, `content/`, `types/`, config.
- **Backend**: `services/backend/src/` (*.ts) — break down by `routes/`, `services/`, `db/`, `auth/`, `embeddings/`, `migrations/`, `observability/`, `app/`, `config/`, `clients/`.
- **Design System**: `services/public-runtime/src/design-system/` (*.ts, *.tsx, *.css).
- **CLI**: `packages/lp-cli/src/` (*.ts) — list each file.
- **API Contracts**: `libs/api-contracts/src/` (*.ts).
- **Infra**: `platform/infra/` (*.sh, *.py, Dockerfile*).

Use `wc -l` via bash, launched as parallel Explore subagents. Report a summary table plus per-domain breakdowns. For files >300 LOC, add a one-line semantic note only if the user explicitly asks for it.

## Deep context index

- `.agents/repo-context/index.md`
