/**
 * `GET /api/v1/runs/{run_id}/status` — CLI run-status polling.
 *
 * Preserves the legacy enrichment strings `enriched` / `pending_enrichment`
 * in the response mapping so old CLI binaries keep parsing the payload.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { getPool } from "../../db/pool";
import { authRequired } from "../../middleware/auth";
import { AuthErrorMessages } from "../../shared/error-messages";
import { codedError, simpleError } from "../../shared/error-responses";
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
      return c.json(
        simpleError(
          `\`run_id\` "${runId}" is not a valid UUID — expected 8-4-4-4-12 hex chars (e.g. abc12345-...).`,
        ),
        422,
      );
    }
    const user = c.get("user");
    if (!user) return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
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
      return c.json(
        simpleError(
          "Could not fetch run status (DB read failed). Retry safe in 30s.",
        ),
        500,
      );
    }
  });
}
