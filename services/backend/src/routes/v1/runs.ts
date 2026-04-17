/**
 * `GET /api/v1/runs/{run_id}/status` — CLI run-status polling.
 *
 * Port of `ingestion/api/routes.py::get_run_status`. Preserves the legacy
 * enrichment strings `enriched` / `pending_enrichment` in the response
 * mapping so old CLI binaries keep parsing the payload.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { getPool } from "../../db/pool";
import { authRequired } from "../../middleware/auth";
import { simpleError } from "../../shared/error-responses";
import {
  getRunStatus,
  RunForbiddenError,
  RunNotFoundError,
} from "../../services/cli/runs";
import { isUuid } from "../../shared/uuid";

export function registerRunStatusRoute(app: Hono<AppEnv>): void {
  app.get("/api/v1/runs/:run_id/status", authRequired(), async (c) => {
    const runId = c.req.param("run_id");
    if (!isUuid(runId)) {
      return c.json(simpleError("Invalid run_id format"), 422);
    }
    const user = c.get("user");
    if (!user) return c.json(simpleError("Not authenticated"), 401);
    try {
      const payload = await getRunStatus(getPool(), runId, user.email);
      return c.json(payload, 200);
    } catch (err) {
      if (err instanceof RunNotFoundError) {
        return c.json(simpleError(err.message), 404);
      }
      if (err instanceof RunForbiddenError) {
        return c.json(simpleError(err.message), 403);
      }
      console.error("Error fetching CLI run status:", err);
      return c.json(simpleError("Failed to fetch run status"), 500);
    }
  });
}
