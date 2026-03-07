# GPT-5.4 Refactor Work Packages

## Execution Directive (Standard)

```text
start implementing fixes per work package: docs/refactor/gpt5-4-refactor/

if a directory path is provided (for example `docs/review/workpackages_<name>_<date>/`):
- scan all markdown files in that directory
- read `overview.md` first (required canonical status summary)
- start from the primary entry doc (`overview.md` when present, otherwise first alphabetical markdown file)
- continue from the first non-done `WP-*` status across the directory

ensure changes are non-destructive.
the app is locally hosted at http://localhost:3000 when browser validation is needed, started via `cd services/public-runtime && bun run dev`.
use playwright/browser tooling to validate runtime behavior and impact.

when each work package item is implemented:
- update that WP section with:
  - updated Recommendation rationale (coding rules + smell mitigation references)
  - Implementation status (YYYY-MM-DD)
  - Why this works
  - Proof / validation
  - How to test
- mark the WP title status line as [Status: Done YYYY-MM-DD]
- update `overview.md` rollup row for that `WP-*` with status, last-updated date, proof pointer, and next action

commit and push periodically as coherent checkpoints.
update relevant AGENTS.md files, and add scoped AGENTS.md files when durable guidance is missing.

when all work packages are done:
- run the GitHub code-review refactor loop for PR #<PR_NUMBER> until:
  - all required checks pass
  - no new actionable review comments remain
- create a staging release
- only after staging release, update Linear issue <LINEAR_ISSUE_ID> with shipped outcomes and move it to In Review

this command may be repeated.
if staging release already exists for this work package, treat repeats as reminder signals and continue only unfinished steps.

be mindful of cross-file architecture goals, non-destructive validation plans, and overarching project outcomes.
open and apply skill references listed in the work package (not just skill names), including coding refactoring and coding code-smells references.
default to hard cutovers; do not add fallback branches/shims unless explicitly approved with owner + removal date + tracking issue recorded in the work package.
```

## Metadata

- Created date: 2026-03-06
- Scope: LOC-reduction refactor audit across `services/` and `src/local_pulse/`
- Input sources used for audit: parallel read-only audits for each subtree; repo router notes in `AGENTS.md`, `services/public-runtime/AGENTS.md`, `src/local_pulse/ingestion/AGENTS.md`, and `platform/infra/AGENTS.md`
- Constraints, including non-destructive migration requirement:
  - planning-only deliverable
  - hard cutovers by default
  - user-requested location is `docs/refactor/gpt5-4-refactor`
  - work packages should remove duplication rather than add new compatibility layers
  - `platform/infra` is intentionally out of scope because the current GCP stack is being retired in favor of a Hetzner migration
- Skill references to invoke (global):
  - `skills/coding/SKILL.md` (resolved in this environment to `/Users/swadhinnanda/.codex/skills/coding/SKILL.md`)
  - `skills/coding/references/refactoring/workpackage-execution-directive.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/references/refactoring/workpackage-execution-directive.md`)
  - `skills/coding/references/code-smells/smells/index.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/references/code-smells/smells/index.md`)
  - `skills/coding/references/code-smells/smells/codex-code-smell.md` (resolved to `/Users/swadhinnanda/.codex/skills/coding/references/code-smells/smells/codex-code-smell.md`)

## Background

The audit converged on the same failure mode in both active codebase slices: orchestration logic has been extracted partway, but not far enough. The result is repeated setup/validation/persistence flows, duplicate route or handler surfaces, and compatibility code that keeps old and new paths alive together. The work packages below focus on introducing a single owner for each repeated primitive so that future changes stop fanning out across many files. `platform/infra` findings were intentionally removed from this execution plan because that area is being replaced rather than refactored.

## Overarching goals

- Remove duplicated endpoint, handler, provider, and deploy-script scaffolding.
- Introduce shared modules only where they replace existing copy/paste or fallback chains.
- Delete dead or compatibility-only surfaces once the canonical path is in place.
- Keep each work package independently executable and non-destructive.

## Non-goals

- No full-stack redesign of the public runtime or ingestion topology.
- No speculative “framework” abstractions without a measurable LOC or maintenance reduction.
- No new runtime fallbacks, dual-read paths, or indefinite deprecation shims.

## Work package rollup

| WP ID | Status | Last updated | Proof / validation pointer | Next action |
| --- | --- | --- | --- | --- |
| WP-01 | Done | 2026-03-07 | 77/77 tests pass; `wp-01-services.md` -> `WP-01` | -- |
| WP-02 | Done | 2026-03-07 | typecheck + 11/11 tests pass; `wp-01-services.md` -> `WP-02` | -- |
| WP-03 | Done | 2026-03-07 | 33/33 tests pass; `wp-01-services.md` -> `WP-03` | -- |
| WP-04 | Done | 2026-03-07 | 749/749 frontend tests pass; `wp-01-services.md` -> `WP-04` | -- |
| WP-05 | Done | 2026-03-07 | 78/78 MCP tests pass; all pre-commit hooks pass; `wp-02-src-local-pulse.md` -> `WP-05` | -- |
| WP-06 | Todo | 2026-03-06 | Pending; `wp-02-src-local-pulse.md` -> `WP-06` | Design shared media artifact/storage contracts |
| WP-07 | Todo | 2026-03-06 | Pending; `wp-02-src-local-pulse.md` -> `WP-07` | Define provider-agnostic enrichment orchestration template |
| WP-08 | Todo | 2026-03-06 | Pending; `wp-03-delete-first.md` -> `WP-08` | Codemod internal imports off shim modules and remove alias APIs |
| WP-09 | Todo | 2026-03-06 | Pending; `wp-03-delete-first.md` -> `WP-09` | Collapse duplicate helper glue and shared constant drift |
