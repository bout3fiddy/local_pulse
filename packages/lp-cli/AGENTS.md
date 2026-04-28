# `localpulse` CLI

## Teaching agents via the CLI

The CLI is the primary surface through which agents create event drafts on Local Pulse. All editorial discipline is communicated through the CLI itself — help text, the input JSON Schema (`drafts schema`), the audit output (each finding ships `inline_rule` + `charter_anchor`), and the `drafts lint` iteration loop. North star:

> A Haiku agent invoked with a two-sentence task ("ingest this URL as a draft on Local Pulse") and no briefing about the product, schema, or charter should produce an editorially clean, structurally rich draft using **only** the CLI's own output (`--help`, `drafts schema`, `drafts lint` findings carrying inline rule text). The user is a human in a rush; the CLI is the tutor.

Guardrails:
- **Do not reintroduce the copywriter agent or enrichment pipeline.**
- Minimal user prompt, CLI as the source of directives. If an agent needs extra context to produce a good draft, the gap is in the CLI (audit `inline_rule`, help string, charter prose, schema), not in the prompt. Never patch around a teaching gap by lengthening the agent brief — tighten the CLI instead.
- Default agent model for ingest runs is **Haiku**, not Opus. If a Haiku run fails to hit quality, the CLI is under-teaching — fix the CLI surface, don't escalate the model.
- Keep validation **structural** (field shape, length caps, counts, regex on prose). Entity vocabulary stays free-form (see root AGENTS.md guardrail) — never pattern-match on `entity_type`, `event_role`, or tag values.
- Treat audit findings as the primary teaching surface: every emitted finding carries `rule_id`, `inline_rule` (the violated rule's text), and `charter_anchor` (the deep-link section in `draft-quality.md`).
- **Every audit-running surface blocks** (since v0.13.0): `events publish`, `drafts create`, `drafts edit --set`, `drafts lint` all exit non-zero with `audit_blocking` (or `poster_slop`) on any finding. Read-only surfaces (`drafts list`, `drafts edit <id>` without `--set`, `drafts schema`) do not run the audit. There is no `--allow-warnings` / `--force` / `--dismiss-*` opt-out — the only declarative escape is `is_music_event: false` in the JSON for non-music events.

## Where the charter lives

- Canonical charter: `libs/api-contracts/src/docs/draft-quality.md`. **Single source of truth.** Do not duplicate its content into AGENTS.md or help strings — Bun consumers (CLI, backend) load it via `import … with { type: "text" }` from `@localpulse/api-contracts/docs/charter-text`; the SPA loads it via Vite's `?raw` from `@localpulse/api-contracts/docs/draft-quality.md?raw`; the backend serves it at `/.well-known/localpulse/charter.md`. The `/dev` Charter tab renders it verbatim.
- Agents read editorial rules via the audit findings the CLI emits — each carries `rule_id`, `inline_rule`, and `charter_anchor` (a section id in `draft-quality.md`). The full prose is on `/dev` and at `/.well-known/localpulse/charter.md`.
- When tightening a rule: edit the charter + (if structural) add a matching `auditX` function in `src/lib/audit/event-draft-audit.ts` + register the rule in `libs/api-contracts/src/audit/rules.ts`. Drift tests guard the alignment.

## Single source of truth for docs

The CLI's shipping surface has four rendered outputs now: `localpulse <cmd> --help`, the `/dev` devdocs page in the frontend, the `buildAgentReference()` text agents copy from `/dev`, and the backend's `/.well-known/localpulse/*` agent-discovery endpoints (event-schema.json, audit-checks.json, charter.md, event-example.json) which the public-runtime never touches but agents fetch directly. All four render from `libs/api-contracts/src/docs/` (the cross-runtime primitives — audit, flags, schema, charter, types) plus `packages/lp-cli/src/docs/commands.ts` (the CLI command shape). When adding or renaming a subcommand, flag, exit code, schema section, or charter heading:

1. Edit `packages/lp-cli/src/docs/commands.ts` for command shape, **or** `libs/api-contracts/src/docs/{audit,flags,schema,charter,draft-quality.md}.ts` for any data the backend also serves. **Never edit `packages/lp-cli/src/help.ts`** — it is a thin renderer over `renderHelpById()`. **Never edit `packages/lp-cli/src/docs/{audit,flags,schema,charter,charter-text}.ts`** — those are re-export shims; the source of truth is api-contracts.
2. `cd packages/lp-cli && bun test` — shape tests (`src/docs/commands.test.ts`) + render-help snapshot tests (`src/docs/render-help.test.ts`) must pass. The snapshot locks `renderHelp` output byte-for-byte against each command's `helpText`.
3. If you changed user-visible behavior, bump `packages/lp-cli/package.json#version` in the same commit. `/dev` reads that version via `@localpulse/cli/docs#CLI_VERSION` and displays it in the Install section. The backend's `/.well-known/localpulse/index.json` manifest also surfaces this version, so agents see consistent versioning across surfaces.
4. Start the frontend dev server and load `/dev`. Confirm the new section/flag renders and `CLI_VERSION` matches the new value.
5. Charter section headings (`## <name>` in `draft-quality.md`) are the contract with `AUDIT_RULES[*].charter_anchor` (the per-finding deep link), the `/dev` Charter sub-nav (`CHARTER_SECTIONS`), and the backend's served charter. Renaming one is a cross-surface change — update the shape tests.

Frontend imports CLI command metadata via the workspace path alias (`@localpulse/cli/*`) configured in `services/public-runtime/{tsconfig.json,vite.config.ts,vitest.config.ts}`; cross-runtime docs (audit, schema, charter) flow through `@localpulse/api-contracts/docs`. Keep `packages/lp-cli/src/docs/` free of Bun-only syntax — the only Bun-specific file is `libs/api-contracts/src/docs/charter-text.ts`, and the SPA's tsconfig avoids it because the api-contracts barrel does not re-export it (Vite consumers use the markdown subpath instead).

## Shipped surfaces

| Surface | Purpose |
|---|---|
| `localpulse drafts create` | Upload a draft; audit runs + prints a summary card. **Audit blocks on any finding** (parity with publish, WP-01). |
| `localpulse events publish` | Create + publish. Audit **blocks** on any finding. Prints a post-publish counts card. |
| `localpulse drafts edit --set` | Update a draft's fields in place. Audit runs on the merged event_data and **blocks** the edit on any finding (no PATCH if blocked). |
| `localpulse drafts lint <file>` | Offline schema validate + audit. **Blocks** (exit non-zero) on any finding. No network, no poster required. Drives the agent iteration loop. |
| `localpulse drafts schema [--field <path>]` | Prints the JSON Schema for the event-input payload. Read-only — no audit. `--field` returns a fragment via dotted-bracket paths matching audit `field` paths. |
| `localpulse drafts delete <id>` | Delete a draft. Used for local iteration rollback. |
| `drafts create --help` / `publish --help` | Each carries a compact Quality checklist block and points at the `/dev` charter for the prose. |

The post-create/post-publish summary card (paragraph count, entity / link ratio, embed count, top-3 audit nudges) lives in `src/lib/audit/summary-card.ts`. `buildSummaryCard(data, findings?)` takes precomputed findings to avoid double-auditing — callers that already have the findings should pass them.

## Audit module

`src/lib/audit/event-draft-audit.ts` holds **~15 structural rules**, each a pure `(EventDraftData) => AuditFinding[]`:

- Core: title / venue / date-in-future placeholders; discoverability; content presence; pricing coherence; lineup presence; entity quality.
- Editorial: paragraph sentence count, word count, char count; description/paragraph duplication (char overlap) + semantic overlap (token-set Jaccard); logistics duplication vs `lineup_text`; banned-voice regex on prose; under-linked entities; entity/performer ratio; embed presence; tag echo of venue/title; inline-separator detection (`·|–—•/`); biographical density (year tokens, repeated performer names); pricing-in-`lineup_text`; multiple-embeds.

Shared helpers: `tokenize`, `tokenOverlap`, `wordCount`, `countTerminalPunctuation`. The word / sentence helpers are exported so `summary-card.ts` reuses them without reimplementing regex logic.

When adding a rule, follow the pattern:
1. Define thresholds / regexes at module top with the other constants.
2. Write a pure `auditXyz(data)` helper that returns `AuditFinding[]`.
3. Compose it into `auditEventDraftData` after existing rules.
4. Write positive + negative tests in `event-draft-audit.test.ts`.
5. Add the corresponding charter section (or update an existing one) in `libs/api-contracts/src/docs/draft-quality.md`.
6. Action lines in findings should reference `--section <name>` for discoverability.

Five drafts created by parallel subagents against prod (TivoliVredenburg events) went `ready` but read as editorial disasters: biographical walls of text, banned marketing phrases (*"Get ready to have the time of your life!"*, *"celebrated… elegant… renowned"*), venue-room entities, dead composers as entities, absent 1987 film actors as entities, `·`-separator logistics dumps in `lineup_text`, zero embeds for music events, tags echoing venue names. Across 5 drafts: 28 entities, only 6 carrying any URL; every paragraph-body duplicated structural data that already lived in `lineup_text`.

The shipped audit now catches every category above. Round 4's minimal-prompt validation (25-word prompts, no charter inline) produced drafts whose independent lint ran clean once non-music events declared `is_music_event: false` (the sole declarative suppressor for music-specific gates), proving the CLI teaches on its own.

## Non-goals

- No LLM / model-driven rewriter inside the CLI. The CLI informs; the agent composes.
- No semantic allowlists for `entity_type`, `event_role`, `tags`, or `event_type` values. Validation stays structural (length, count, regex on prose) — the charter teaches.
- No reintroduction of the copywriter / enrichment pipeline, or any async worker that edits drafts after creation.
- Every audit-running surface (publish / create / edit --set / lint) blocks on any editorial finding. The only declarative suppressor for music-specific gates is `is_music_event: false` in the event JSON.
- No `drafts template` subcommand (considered but skipped — `drafts schema` + `drafts lint` (with inline rule text) together cover the same teaching surface).

---

- **Source**: `packages/lp-cli/` (`@localpulse/cli`, TypeScript/Bun). Published to npm as `@localpulse/cli`.
- **Linked globally** via `bun install -g @localpulse/cli`; symlink at `~/.bun/bin/localpulse` points into the repo source — edits to `packages/lp-cli/src/` take effect immediately without re-linking.
- **Config file**: `~/.config/localpulse/config.json`.

## Targeting an API URL

| Priority | Method | Example |
|----------|--------|---------|
| 1 (highest) | Env var | `LP_API_URL=http://localhost:8000 localpulse events search "test"` |
| 2 | Persistent config | `localpulse config set api-url http://localhost:8000` |
| 3 (default) | Production | `https://localpulse.nl` (restored by `localpulse config reset`) |

Check current target: `localpulse config` (or `localpulse config --json`).

## Commands quick-ref

| Command | Purpose | Key flags |
|---------|---------|-----------|
| `events publish <event.json> <poster> [extra...]` | Publish event + media | `--dry-run`, `--json`, `--quiet` |
| `events search <query>` | Search upcoming events | `--city`, `--date`, `--all`, `--limit`, `--json`, `--quiet` |
| `events edit <poster_id>` | View/update published event (incl. entities) | `--set key=value` (repeatable), `--dry-run`, `--json` |
| `drafts list` | List submission drafts | `--status <uploading\|ready\|failed>`, `--json`, `--quiet` |
| `drafts create <event.json> <poster> [extra...]` | Create draft without publishing | `--dry-run`, `--json`, `--quiet` |
| `drafts edit <draft_id>` | View/update a draft's fields in place | `--set key=value`, `--dry-run`, `--json` |
| `drafts delete [<draft_id>]` | Single delete OR batch via selector | `--status`, `--older-than`, `--if-exists`, `--dry-run`, `--json`, `--quiet` |
| `auth login --token <token>` | Authenticate | `auth status`, `auth logout` |
| `config` | Show/change config | `set api-url <url>`, `reset` |

All commands accept `--json` for structured output and `--quiet` (`-q`) for one bare value per stdout line on the success path. JSON wins on conflict and the override surfaces as a `warning.flag_conflict` event on stderr.

A quality audit runs on every audit-running surface (`events publish`, `drafts create`, `drafts edit --set`, `drafts lint`) and **blocks** on any finding (`audit_blocking` for editorial findings, `poster_slop` for poster-content findings). There is no per-invocation override for music-specific gates (embeds, performers/entities) — declare `is_music_event: false` in the JSON for non-music events instead.

**Idempotency.**
- `drafts create` is idempotent on the primary poster bytes. The backend dedupes via `(user_email, primary_poster_sha256)` (partial unique index). A second invocation with the same poster reuses the existing draft, returning `code: "draft_reused"`, `created_new: false`, exit 0.
- `drafts delete --if-exists` swallows a 404 into `code: "draft_already_absent"`, exit 0.
- `drafts delete --status <s> [--older-than <duration>]` lists matching drafts via the same server-side filter as `drafts list` and deletes them client-side; combine with `--dry-run` for a `would_delete[]` preview.
- `events publish` exits 5 (`duplicate_already_published`) on a metadata match — do not retry, use the returned URL.

## `--json` envelope contract (since 0.12.0)

Machine-readable output is the teaching surface for agents. Every `--json` stdout payload is one of two shapes, keyed by the non-negotiable `status` discriminant.

**Success envelopes**:
```
{ "status": "success", "code": <command-specific>, ...payload }
```
Command-specific fields follow (`draft_id`, `event_url`, `summary`, …). `publish --json` additionally carries `check_warnings[]` — network-bound probe failures (venue Places API, embed URL liveness) that couldn't complete but didn't block the publish. `publish` also carries `published_new: true` so the three-field redundancy (status + code + published_new) mirrors the failure envelope.

**Failure envelopes**:
```
{ "status": "failure", "code": <FailureCode>, "message": <string>,
  "next_action": { "action": <string>, ...rest },
  "exit_code": <number>, ...ctx }
```
Three independent fields (`status`, `code`, `next_action.action`) all redundantly say "not a success"; agents branch on `status === "failure"` first, read `code` for the class, then dispatch on `next_action.action` for the next step. No single-field heuristic is safe. The `remedy` prose field is gone — human-mode output renders prose from `next_action` at display time.

**`message` is load-bearing.** WP-07 (2026-04-25) made the `message` field useful enough to act on — it now names the specific failure, names the next action, and inlines IDs/URLs/paths. Backend message discipline lives in `services/backend/AGENTS.md` § Error message discipline; the drift test there forbids placeholder phrases. The CLI passes `message` through verbatim, so backend changes to message text reach agents without a CLI bump.

**`code` taxonomy** (stable across commands):

**Success codes** (always `status: "success"`, exit 0):

| `code` | Where | Notes |
|---|---|---|
| `published` | `events publish` | Carries `publish_status`, `published_new`, summary, `check_warnings[]`. |
| `draft_created` | `drafts create` | New draft inserted. `created_new: true`. |
| `draft_reused` | `drafts create` | Server returned an existing draft via poster-SHA collision. `created_new: false`. Retries are observably idempotent. |
| `draft_read` / `draft_edited` | `drafts edit` | View / update path. |
| `draft_deleted` | `drafts delete` (single) | One row removed. |
| `draft_already_absent` | `drafts delete --if-exists` | 404 swallowed into success; `next_action: skip` (reason: `already_absent`). |
| `drafts_batch_deleted` | `drafts delete --status` | Batch result. Carries `deleted[]`, `skipped[]`, counts, selector echo. |
| `drafts_listed` | `drafts list` | Carries `total`, `counts`, `drafts[]`. |
| `lint_clean` / `lint_findings` | `drafts lint` | (`lint_findings` ships as a `failure` envelope in JSON mode — see below.) |
| `edit_read` / `edit_applied` | `events edit` | View / update path. |
| `dry_run_valid` | `--dry-run` paths | `dry_run: true`. Schema variants by `target`: `"draft" \| "event" \| "drafts.create" \| "drafts.delete"`. Edit dry-runs carry `changes[]`; delete dry-runs carry `would_delete[]`; the shared `events publish` / `drafts create` dry-run path emits `target: "drafts.create"` with the audited draft summary. |
| `search_results` | `events search` | Carries `results[]`, `next_cursor`. |
| `auth_ok` / `auth_anonymous` / `auth_logged_out` | `auth …` | |
| `config_printed` / `config_updated` / `config_reset` | `config …` | |

**Failure codes** (always `status: "failure"`):

| `code` | Exit | Default `next_action.action` | Meaning |
|---|---|---|---|
| `schema_invalid` | 1 | `fix_input` (per-finding) | Schema validation failed. Carries `findings[]` with per-row `next_action`. `stage: "schema" \| "read" \| "server"`. |
| `audit_blocking` | 1 | `fix_audit` | Publish blocked on editorial audit findings. |
| `duplicate_already_published` | 5 | `skip` (reason: `duplicate`) | 409 on publish. Carries `existing_resource_id`, `existing_event_url`, `published_new: false`. |
| `draft_not_found` | 6 | `ask_human` (reason: `id_unknown`) | Draft UUID not found. |
| `not_found` | 6 | `ask_human` (reason: `id_unknown`) | Published-event UUID not found. |
| `auth_required` | 2 | `fix_auth` (command: `auth login --device`) | No valid token. |
| `auth_token_invalid` | 2 | `fix_auth` | 401/403 mid-operation. |
| `auth_device_pairing_required` | 4 | `pair_device` | Live pending pairing exists; show `verification_uri_complete` and rerun. |
| `auth_device_pairing_failed` | 2 | `ask_human` (reason: `pairing_limit`) | Backend rejected device pairing (e.g. max active tokens). |
| `server_error_5xx` | 3 | `retry` (retry_after_seconds: 30) | Backend 5xx. |
| `validation_error_422` | 1 | `fix_input` | 422 without structured `validation_issues[]` (promotion failed). |
| `rate_limited_429` | 1 | `retry` (retry_after_seconds from body) | 429. |
| `network_unreachable` | 1 | `ask_human` (reason: `network`) | Fetch failed (ConnectionRefused, DNS, timeout). |
| `usage_error` | 1 | `ask_human` (reason: `usage`) | Bad args / unknown command. |
| `api_error_other` | 1 | `ask_human` (reason: `unexpected_status`) | Other 4xx. |

**Per-command `next_action.action` vocabulary** (each command declares its own union at the top of its file):

| Command | Success `code` values | `action` values emitted |
|---|---|---|
| `events publish` | `published` | `skip`, `fix_poster`, `fix_input`, `fix_audit`, `fix_auth`, `retry`, `ask_human` |
| `events search` | `search_results` | (no command-local failures) |
| `events edit` | `edit_read`, `edit_applied`, `dry_run_valid` | `fix_input`, `ask_human`, `fix_auth`, `retry` |
| `drafts create` | `draft_created`, `draft_reused` | same as `events publish` minus `skip` |
| `drafts list` | `drafts_listed` | (no command-local failures) |
| `drafts lint` | `lint_clean`, `lint_findings` | `fix_input`, `fix_file` |
| `drafts delete` | `draft_deleted`, `draft_already_absent`, `drafts_batch_deleted`, `dry_run_valid` | `skip` (`already_absent`), `ask_human`, `retry`, `fix_auth` |
| `drafts edit` | `draft_read`, `draft_edited`, `dry_run_valid` | `fix_input`, `ask_human`, `fix_auth`, `retry` |
| `auth login` / `auth status` | `auth_ok`, `auth_anonymous` | `pair_device`, `fix_auth`, `retry`, `ask_human` |
| `auth logout` | `auth_logged_out` | — |
| `config` | `config_printed`, `config_updated`, `config_reset` | (usage errors only) |
| `_shared` dry-run (events publish / drafts create) | `dry_run_valid` | `fix_audit`, `fix_input` |

**Progress events** (stderr) use `event:` instead of `status:` to mark non-terminal signals. Publish emits `draft_creating`, `draft_created`/`draft_reused`, `media_uploading`, `event_data_saving`, `publishing`, plus `draft_cleanup_*` / `collision_upload_failed` on failure. Device-flow login emits `device_code_issued` with `next_steps`. These never carry `status` or `next_action` — they describe progress, not outcomes.

**Warnings** (stderr) use `event: "warning.<name>"` — `warning.config_corrupted`, `warning.credentials_corrupted`, `warning.pending_device_corrupted`, etc.

Any change to envelope shape (new `code`, new success fields, new progress/warning events) MUST bump `packages/lp-cli/package.json#version`. CLI stays **pre-1.0** — breaking changes bump the minor (0.x.0), additive changes bump the patch (0.x.y). The 0.11.0 → 0.12.0 bump is the hard cutover that introduced the `status`/`code`/`next_action` envelope.

## Version & updates

- Check version: `localpulse --version`.
- The CLI runs directly from repo source via the Bun symlink. To get the latest version: `cd packages/lp-cli && git pull && bun install` (only needed if dependencies changed; code changes are picked up automatically).
- Build standalone binaries: `cd packages/lp-cli && bun run build` (current platform) or `bun run build:all` (darwin-arm64, darwin-x64, linux-x64) → outputs to `packages/lp-cli/dist/`.

### Stale global symlink gotcha

`~/.bun/bin/localpulse` can end up pointing at the npm-published tarball (`~/.bun/install/global/node_modules/@localpulse/cli`) instead of this repo — for example after a stray `bun install -g @localpulse/cli`. When that happens, locally-added commands (`drafts schema`, `drafts lint`, `drafts delete`, newer audit rules, updated help text) silently go missing and `localpulse --help` shows an older surface than `src/index.ts`. Symptoms: agents report "CLI missing command" and fall back to `bun run src/index.ts`. Fix: `cd packages/lp-cli && bun link` — re-registers the local package into the same global slot so edits to `src/` apply immediately. Re-check with `localpulse --help` (should list `drafts schema | lint | delete`) and `ls -la ~/.bun/bin/localpulse` (should resolve into `~/.bun/install/global/node_modules/@localpulse/cli → packages/lp-cli`). No automation enforces this today; run `bun link` when in doubt.

## Auth

- Production requires a token: `localpulse auth login --token lp_cli_...`.
- Local dev (`localhost`) skips auth automatically.
- Env override: `LP_TOKEN=<token>` (takes precedence over stored credential).
- Check status: `localpulse auth status` (or `--json`).

## Publishing to npm

The committed `package.json` lists `@localpulse/api-contracts` as a workspace dependency. That package is intentionally unpublished (`private: true`), so publishing the CLI source tree as-is produces a tarball with a dep npm cannot resolve. Publishing therefore goes through a bundle step that inlines the workspace contracts into a single ESM file.

```bash
# Preview the bundle + synthesized manifest without publishing
cd packages/lp-cli && bun run release:prepare
ls dist/release/            # → localpulse.js, package.json, README.md
cat dist/release/package.json   # no workspace: deps; zod is the sole runtime dep

# Publish
cd packages/lp-cli && bun run release:publish
```

`scripts/prepare-release.ts` rebuilds `dist/release/` from scratch on every run. Do **not** hand-edit files under that path — they are regenerated. `dist/release/` is git-ignored via the repo-level `dist/` rule.

Never run `npm publish` from `packages/lp-cli/` directly; it will publish broken tarballs.

## Testing the published CLI against production

The dev symlink (`~/.bun/bin/localpulse`) runs repo source directly. To test the npm-published version without conflicting with the dev setup:

```bash
# 1. Publish latest (see "Publishing to npm" above)
cd packages/lp-cli && bun run release:publish

# 2. Run the published version ephemerally (no install conflict)
LP_API_URL=https://localpulse.nl bunx @localpulse/cli@latest search "amsterdam"
LP_API_URL=https://localpulse.nl LP_TOKEN=lp_cli_... bunx @localpulse/cli@latest edit <poster_id> --set title="Test"
```

- `bunx` runs the npm version without touching the dev symlink.
- `LP_API_URL` overrides the persistent config (which may point at localhost) so you don't need to `config reset`.
- `LP_TOKEN` injects auth without storing credentials.
