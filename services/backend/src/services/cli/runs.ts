/**
 * Run-status polling for the CLI.
 *
 * Port of `ingestion/api/routes.py::get_run_status` +
 * `ingestion/api/routes.py::_build_run_status_response`.
 *
 * The Python handler still emits the legacy enrichment status strings
 * `enriched` / `pending_enrichment` for back-compat with installed CLI
 * clients that poll row state. New events go straight to `compiled` via
 * `PublishService`, but the response mapping below preserves the full set
 * so old `localpulse publish` binaries keep parsing the payload.
 */

import { getSettings } from "../../config/env";
import type { PostgresClient } from "../../db/pool";

export const LEGACY_RUN_STATUS_READY = "enriched" as const;
export const LEGACY_RUN_STATUS_PROCESSING = "pending_enrichment" as const;

export interface RunStatusResponse {
  readonly run_id: string;
  readonly poster_id: string;
  readonly status: string;
  readonly is_ready: boolean;
  readonly is_processing: boolean;
  readonly is_rejected: boolean;
  readonly rejection_reason: string | null;
  readonly is_failed: boolean;
  readonly failed_reason: string | null;
  readonly title: string | null;
  readonly published: boolean;
  readonly event_url: string | null;
  readonly terminal: boolean;
}

interface RunStatusRow {
  readonly poster_id: string;
  readonly status: string;
  readonly uploaded_by: string | null;
  readonly failed_reason: string | null;
  readonly published: boolean | null;
  readonly title: string | null;
  readonly is_safe: boolean | null;
  readonly rejection_reason: string | null;
}

export class RunNotFoundError extends Error {
  constructor() {
    super("Ingest run not found");
    this.name = "RunNotFoundError";
  }
}

export class RunForbiddenError extends Error {
  constructor() {
    super("Not authorized to view this ingest run");
    this.name = "RunForbiddenError";
  }
}

export async function fetchRunStatusRow(
  sql: PostgresClient,
  runId: string,
): Promise<RunStatusRow | null> {
  const rows = await sql<RunStatusRow[]>`
    SELECT
      p.poster_id,
      p.status,
      p.uploaded_by,
      p.failed_reason,
      p.published,
      e.title,
      e.is_safe,
      e.rejection_reason
    FROM posters p
    LEFT JOIN events e ON p.poster_id = e.poster_id
    WHERE p.poster_id = ${runId}
    LIMIT 1
  `;
  return rows[0] ?? null;
}

function buildEventUrl(runId: string): string {
  const base = getSettings().services.siteUrl.replace(/\/+$/, "");
  return `${base}/event/${runId}/`;
}

/**
 * Build the CLI run-status response from a persisted row. Preserves the
 * legacy enrichment flags so older installed CLI binaries keep interpreting
 * the payload correctly.
 */
export function buildRunStatusResponse(
  row: RunStatusRow,
  runId: string,
): RunStatusResponse {
  const status = String(row.status);
  // `enriched` == pre-Phase 4 ready state; new events emit `compiled`.
  const isReady = status === LEGACY_RUN_STATUS_READY || status === "compiled";
  // Legacy rows may still be in `pending_enrichment`; new rows never are.
  const isProcessing = status === LEGACY_RUN_STATUS_PROCESSING;
  const isRejected = row.is_safe === false;
  const isFailed = status === "failed";
  const published = row.published === null ? true : Boolean(row.published);
  return {
    run_id: runId,
    poster_id: runId,
    status,
    is_ready: isReady,
    is_processing: isProcessing,
    is_rejected: isRejected,
    rejection_reason: isRejected ? (row.rejection_reason ?? null) : null,
    is_failed: isFailed,
    failed_reason: isFailed ? (row.failed_reason ?? null) : null,
    title: row.title ?? null,
    published,
    event_url: isReady ? buildEventUrl(runId) : null,
    terminal: isReady || isRejected || isFailed,
  };
}

/**
 * Fetch run status with owner-only visibility. Throws `RunNotFoundError`
 * when no row matches, `RunForbiddenError` when ownership mismatches.
 */
export async function getRunStatus(
  sql: PostgresClient,
  runId: string,
  userEmail: string,
): Promise<RunStatusResponse> {
  const row = await fetchRunStatusRow(sql, runId);
  if (!row) {
    throw new RunNotFoundError();
  }
  const ownerEmail = String(row.uploaded_by ?? "")
    .trim()
    .toLowerCase();
  if (ownerEmail !== userEmail.trim().toLowerCase()) {
    throw new RunForbiddenError();
  }
  return buildRunStatusResponse(row, runId);
}
