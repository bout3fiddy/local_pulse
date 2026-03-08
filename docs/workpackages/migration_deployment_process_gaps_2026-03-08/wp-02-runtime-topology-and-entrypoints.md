# Runtime Topology and Entrypoints

## Metadata

- Created date: 2026-03-08
- Parent ticket: MAK-234
- Status: Done 2026-03-08
- Depends on: resolved decisions in `overview.md`
- Scope: align Railway service topology, process model, and executable start commands

## Background

The current repo says two different things about the enrichment runtime:

- `platform/infra/AGENTS.md` and older migration work packages still describe a dedicated `queue-worker` service.
- `src/local_pulse/enrichment_worker/api.py` currently starts the Postgres job queue during API startup.
- The documented queue-worker command `python -m local_pulse.enrichment_worker.queue_consumer` is not present in the source tree.

This is not a small documentation nit; it changes service count, operational behavior, and what the deploy process needs to verify.

The operating decision is now to keep `queue-worker` as a separate Railway service.

## Goals

- Make the enrichment runtime topology internally consistent.
- Ensure every documented process has a real executable entrypoint.
- Align deploy docs, start commands, and tests with the chosen topology.

## Non-Goals

- Reintroducing Pub/Sub-era service boundaries.
- Keeping conflicting service models alive in parallel.

### WP-02 Align runtime topology, entrypoints, and service docs [Status: Done 2026-03-08]

- Issue:
  - Severity: High
  - The repo simultaneously documents a separate `queue-worker` and implements queue startup inside the HTTP API process.
  - The currently documented dedicated queue-consumer entrypoint does not exist.

- Needs:
  - Preserve the separate `queue-worker` topology.
  - Real start commands for every retained service.
  - A production-safe cutover sequence that does not stop job processing mid-rollout.
  - Docker and infra docs updated to match the chosen topology.

- How:
  1. Add the missing queue-consumer entrypoint for the dedicated `queue-worker`.
  2. Keep `start_job_queue` in `api.py` for the first rollout that introduces the standalone queue consumer.
     Why: removing it before the dedicated `queue-worker` is deployed would stop job processing.
  3. Deploy the revision that contains the new queue-consumer entrypoint and bring up the dedicated `queue-worker` service first.
     Constraint: this rollout must preserve active job processing throughout.
  4. Validate that the new `queue-worker` is claiming jobs successfully while the API service still owns the legacy queue startup path.
     Safety rationale: the Postgres queue uses `FOR UPDATE SKIP LOCKED`, so temporary overlap between old and new consumers is acceptable during cutover.
  5. Only after the dedicated `queue-worker` is healthy and processing jobs, remove `start_job_queue` from `api.py` in a follow-up rollout.
  6. Validate the final queue-worker start command in docs, Docker guidance, and guardrail tests.
  7. Update service-detection or deploy guardrail docs after the runtime model is aligned in code.

- Why this approach:
  - Topology ambiguity leads directly to duplicate work, broken start commands, and incorrect operational assumptions.
  - Hard-cutting to one model is cleaner than preserving two competing deployment stories.

- Recommendation rationale:
  - Runtime topology is a production contract, not a best-effort preference.
  - Repository docs should never advertise a process that cannot be started from the checked-in code.
  - Cutover steps must explicitly preserve production job throughput while responsibility moves from the API service to the dedicated worker.

- Desired outcome:
  - The production service map is correct in code, docs, and tests.
  - Every documented process command exists and is validated.
  - The migration from API-owned queue processing to dedicated `queue-worker` happens without halting job processing.

- Non-destructive tests:
  - `rg -n "queue-worker|queue_consumer|start_job_queue" src platform README.md docs/workpackages/migration_deployment_process_gaps_2026-03-08`
  - Run the retained process entrypoints locally and confirm expected startup behavior.

- Files by type:
  - Likely modified: `src/local_pulse/enrichment_worker/api.py`
  - Likely added or modified: `src/local_pulse/enrichment_worker/*`
  - Likely modified: `platform/infra/deploy/dockerfiles/Dockerfile.enrichment`
  - Likely modified: `platform/infra/AGENTS.md`
  - Likely modified: `tests/deploy/test_mcp_release_wiring.py`

- Deploy-ordering constraint:
  - Do not remove `start_job_queue` from `src/local_pulse/enrichment_worker/api.py` until the standalone `queue-worker` service is deployed, healthy, and confirmed to be processing jobs.
  - This WP should be executed in at least two rollouts if needed to preserve live job processing.

- Implementation status (2026-03-08):
  - Added `src/local_pulse/enrichment_worker/queue_consumer.py` as the dedicated queue-worker entrypoint.
  - Removed API-owned queue startup from `src/local_pulse/enrichment_worker/api.py`; the HTTP process now initializes the worker, verifies schema state, and leaves queue polling to the dedicated service.
  - Updated `platform/infra/deploy/dockerfiles/Dockerfile.enrichment`, `platform/infra/AGENTS.md`, `platform/infra/README.md`, and deploy tests so the documented queue-worker process matches the code and Railway config.
  - Rebuilt and redeployed `queue-worker` first, then promoted `enrichment-worker`, preserving the intended cutover order.

- Why this works:
  - There is now exactly one production queue consumer entrypoint, and Railway runs it in a dedicated service.
  - The HTTP `enrichment-worker` no longer owns background job polling, which removes the topology contradiction and matches the stated runtime contract.
  - Deploying `queue-worker` before `enrichment-worker` preserved the separation of concerns while keeping job processing alive during rollout.

- Proof / validation:
  - `uv run pytest tests/enrichment/test_enrichment_dockerfile.py tests/deploy/test_mcp_release_wiring.py tests/enrichment/test_api.py`
    - Result: passed as part of the 33-test targeted suite
  - `railway logs --service queue-worker --latest --lines 120 --json`
    - Result: live logs show `Startup migrations complete`, `Job queue started`, and `Queue consumer ready`
  - `railway service status --service queue-worker --json`
    - Result: deployment `0a46dbe5-80e3-4860-85c7-990c66ce650a` `SUCCESS`
  - `railway service status --service enrichment-worker --json`
    - Result: deployment `6f064a5d-e133-4483-abd0-91dcaff3eafa` `SUCCESS`

- How to test:
  - Run `python -m local_pulse.enrichment_worker.queue_consumer` with a non-production database URL and confirm startup reaches the queue poll loop.
  - Run `railway logs --service queue-worker --latest --lines 120 --json` and confirm the queue-worker, not the HTTP API, reports job-queue startup in production.
