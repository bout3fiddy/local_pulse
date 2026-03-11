---
owner: platform
last_verified: 2026-03-11
---

# Sentry Observability

Use Sentry MCP first for diagnosis. Use `sentry-cli` second for auth verification, releases, monitors, and smoke-test style fallback operations.

## Primary routing

| Question | Primary interface | Why |
| --- | --- | --- |
| What errors spiked? | Sentry MCP `search_events` or `search_issues` | Better aggregation and diagnosis flow. |
| Which issue affects the most users? | Sentry MCP `search_issues` or `get_issue_details` | User counts and issue metadata are already shaped for this. |
| What trace is slow? | Sentry MCP `search_events` and `get_trace_details` | Trace drill-down is richer in MCP. |
| What release likely introduced this? | Sentry MCP `find_releases`, then Railway deploy history | Releases and deploy timing need correlation. |
| Run RCA on a known issue | Sentry MCP `analyze_issue_with_seer` | This is the deepest diagnosis surface. |
| Verify CLI auth or list releases | `sentry-cli` | Operational fallback, not primary diagnosis. |

## MCP-first commands

Use these tool families before reaching for CLI:

- `whoami`
- `find_organizations`
- `find_projects`
- `find_releases`
- `search_issues`
- `get_issue_details`
- `search_issue_events`
- `get_issue_tag_values`
- `search_events`
- `get_trace_details`
- `analyze_issue_with_seer`
- `update_issue`

Prompt patterns that work well:

- `how many errors in the last 24 complete hours for project X`
- `unresolved issues affecting the most users in production`
- `events from the last hour for issue ABC-123`
- `show the slowest traces for the last 24 complete hours`
- `analyze this issue with Seer and suggest a fix`

## First-pass query shaping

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

## CLI preflight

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

## CLI workflows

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

### Monitor fallback

Monitor subcommands vary slightly by installed version. Check the installed help before scripting them:

```bash
sentry-cli monitors --help
```

## `sentry-cli` vs `sentry`

- This repo only requires `sentry-cli` for local fallback paths.
- The newer `sentry` CLI surface may exist in some environments, but the repo-native workflow does not depend on it.
- If both are available, keep diagnosis on MCP, keep release/ops checks on the installed CLI that actually supports the needed subcommands on this machine.

## Freshness and fallback

- Sentry MCP is usually fresher than Postgres `ops_sentry_*` rollups.
- Use Postgres `ops_sentry_project_stats_daily` and `ops_sentry_top_issues_daily` only for normalized historical summaries or when MCP is unavailable.
- Region handling matters on Sentry Cloud. If MCP returns a `regionUrl`, keep using it for follow-up calls.
- If MCP times out, say so explicitly and continue with smaller follow-up calls or CLI release checks rather than abandoning the entire update.

## Fallback order

1. Sentry MCP for diagnosis.
2. `sentry-cli` for auth and release-oriented checks.
3. Railway deploy history for rollout correlation.
4. Postgres `ops_sentry_*` for cached trend summaries.
