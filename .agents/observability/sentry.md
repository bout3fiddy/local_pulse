---
owner: platform
last_verified: 2026-03-12
---

# Sentry Observability

Use this guide only after `lp-obs report infra` or `lp-obs sentry ...` marks the Sentry section unavailable, contradictory, or too coarse for the question, or when you need specialist issue-level actions that the CLI does not expose.

## CLI-first path

- Broad production asks start with `lp-obs report infra`.
- Focused follow-up stays inside the CLI first:

  ```bash
  ./bin/lp-obs sentry counts --profile production --last <window> --format json
  ./bin/lp-obs sentry issues --profile production --last <window> --format json
  ./bin/lp-obs sentry tags --profile production --format json
  ./bin/lp-obs sentry releases --profile production --format json
  ```

Use raw Sentry tools only if those commands still leave the question unresolved.

## When raw Sentry is still appropriate

| Need | Raw interface | Why |
| --- | --- | --- |
| Run RCA on a known issue | Sentry MCP `analyze_issue_with_seer` | This remains the deepest diagnosis surface. |
| Inspect one issue or one trace in detail | Sentry MCP `get_issue_details`, `search_issue_events`, `get_trace_details` | Issue and trace drill-down are richer than a summary report. |
| Reassign, resolve, or ignore a known issue | Sentry MCP `update_issue` | This is an explicit issue-management action, not a reporting path. |
| Verify CLI auth or release fallback | `sentry-cli` | Operational fallback, not primary diagnosis. |

## Raw MCP specialist commands

Use these tool families before reaching for CLI:

- `get_issue_details`
- `search_issue_events`
- `get_issue_tag_values`
- `search_events`
- `get_trace_details`
- `analyze_issue_with_seer`
- `update_issue`

## Raw MCP query shaping

Start narrow on the first request:

- scope to the specific org and project
- use a complete 24-hour or 1-hour window first
- ask for counts before large issue lists or trace sets
- keep initial limits small, usually `5` to `10`

If MCP calls stall or time out:

1. retry with a smaller time window
2. retry with a smaller limit and one dataset at a time
3. split counts, issue lists, traces, and releases into separate calls
4. continue the broader update with Railway and Cloudflare while noting that Sentry MCP timed out

Do not block the whole observability update on one heavy MCP query.

## Raw CLI preflight

```bash
sentry-cli --version
test -n "${SENTRY_AUTH_TOKEN}"
test -n "${SENTRY_ORG}"
test -n "${SENTRY_PROJECT}"
sentry-cli info
```

Optional for self-hosted or region-specific setups:

```bash
test -n "${SENTRY_URL}"
```

## Raw CLI workflows

### Auth and config check

```bash
sentry-cli info
```

### Release listing

```bash
sentry-cli releases list --org "${SENTRY_ORG}" --project "${SENTRY_PROJECT}"
```

### Release details

```bash
sentry-cli releases info --org "${SENTRY_ORG}" <release>
```

### Synthetic event smoke test

```bash
sentry-cli send-event -m "observability smoke test from local_pulse"
```

## `sentry-cli` vs `sentry`

- This repo only requires `sentry-cli` for local fallback paths.
- The newer `sentry` CLI surface may exist in some environments, but the repo-native workflow does not depend on it.
- If both are available, keep the default reporting path on `lp-obs`, keep raw diagnosis on MCP, and keep release or ops checks on the installed CLI that actually supports the needed subcommands on this machine.

## Freshness and fallback

- Region handling matters on Sentry Cloud. If MCP returns a `regionUrl`, keep using it for follow-up calls.
- If MCP times out, say so explicitly and continue with smaller follow-up calls or CLI release checks rather than abandoning the entire update.

## Fallback order

1. `./bin/lp-obs sentry ...`
2. Sentry MCP for issue and trace drill-down or specialist actions.
3. `sentry-cli` for auth and release-oriented fallback checks.
4. Railway deploy history for rollout correlation.
