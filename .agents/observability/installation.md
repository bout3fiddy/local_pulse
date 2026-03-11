---
owner: platform
last_verified: 2026-03-11
---

# Observability Installation

This repo needs a small local CLI baseline before observability workflows are reliable.

## Required CLIs

| Tool | Required for | Install command used on macOS | Verify |
| --- | --- | --- | --- |
| `codex` | Running repo-aware agent prompts | `brew install --cask codex` | `codex --version` |
| `railway` | Service health, deploys, logs, DB bridge | `brew install railway` | `railway --version` |
| `wrangler` | Cloudflare auth and account context | `npm install -g wrangler` | `wrangler --version` |
| `sentry-cli` | Sentry auth and release/ops fallback | `brew install getsentry/tools/sentry-cli` | `sentry-cli --version` |
| `psql` | Postgres observability queries | `brew install libpq && brew link --force libpq` or Postgres.app | `psql --version` |
| `jq` | Parsing JSON and GraphQL responses | preinstalled on macOS or `brew install jq` | `jq --version` |
| `uv` | Python env and `prek` hooks | `brew install uv` | `uv --version` |
| `bun` | Frontend/test tooling | `brew install bun` | `bun --version` |

## Local Codex shortcuts

If your shell defines a local alias such as `codexxx`, it is only a personal shortcut. The repo does not require that alias or wrapper to exist.

Example alias behavior:

```bash
codex --dangerously-bypass-approvals-and-sandbox
```

Use it only if you intentionally want the no-approval, no-sandbox path on your own machine.

## Shared env vars

These are the common observability env vars across the four surfaces.

| Surface | Required env vars | Notes |
| --- | --- | --- |
| Cloudflare | `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_ZONE_ID` | Token must cover the analytics and zone/account reads needed by your account. |
| Railway | `RAILWAY_API_TOKEN` | CLI can also use `railway login`; token is better for non-interactive use. |
| Sentry | `SENTRY_AUTH_TOKEN`, `SENTRY_ORG`, `SENTRY_PROJECT` | Optional `SENTRY_URL` for self-hosted or region-specific routing. |
| Postgres | `DATABASE_URL` | Use a read-only credential when possible. |

Repo-visible observability-related runtime vars already modeled in [settings.py](/Users/swadhinnanda/Projects/git/local_pulse_observability/src/local_pulse/shared/settings.py):

- `SENTRY_API_BASE_URL` or `SENTRY_BASE_URL`
- `SENTRY_ORG_SLUG` or `SENTRY_ORG`
- `SENTRY_PROJECT_SLUG` or `SENTRY_PROJECT`
- `SENTRY_API_TOKEN`
- `ANALYTICS_SENTRY_TOP_ISSUES_LIMIT`
- `GA4_PROPERTY_ID`
- `GA4_ACCESS_TOKEN`
- `GCP_BILLING_PROJECT_ID`
- `GCP_BILLING_DATASET`
- `GCP_BILLING_TABLE`
- `GCP_BILLING_ACCOUNT_ID`
- `GCP_BILLING_ACCESS_TOKEN`
- `OPENROUTER_PROVISIONING_KEY`
- `OPENROUTER_ANALYTICS_BASE_URL`
- `OPENROUTER_ANALYTICS_DAYS`

## Auth preflight

Run only the checks needed for the surface you are about to use.

### Codex

```bash
codex --version
```

### Railway

```bash
railway --version
railway whoami --json
railway status --json
```

### Cloudflare

```bash
wrangler --version
wrangler whoami
test -n "${CLOUDFLARE_API_TOKEN}"
test -n "${CLOUDFLARE_ACCOUNT_ID}"
test -n "${CLOUDFLARE_ZONE_ID}"
```

### Sentry

```bash
sentry-cli --version
test -n "${SENTRY_AUTH_TOKEN}"
test -n "${SENTRY_ORG}"
test -n "${SENTRY_PROJECT}"
sentry-cli info
```

### Postgres

```bash
psql --version
test -n "${DATABASE_URL}"
psql "${DATABASE_URL}" -X -v ON_ERROR_STOP=1 -c 'select now();'
```

## Auth model by surface

- Cloudflare: bearer token plus explicit account and zone identifiers.
- Railway: CLI login or `RAILWAY_API_TOKEN`.
- Sentry MCP: MCP auth is managed by the Codex environment; CLI fallback still needs `SENTRY_AUTH_TOKEN`.
- Postgres: direct `DATABASE_URL` access, preferably read-only.

## Failure modes

- Missing CLI: install it before asking the agent to use that workflow.
- Missing token: do not guess; report the missing env var.
- Wrong Railway link context: fix with `railway link` or explicit `--project/--environment/--service`.
- Wrong Postgres credential: fail closed and request a read-only URL instead of using a wider credential.
