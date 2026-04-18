/**
 * `POST /api/v1/upload` — retired endpoint, emits Gone (410).
 *
 * The response body uses `detail.code` + `detail.message` because older
 * CLI binaries parse that pair to decide whether to point users at the new
 * drafts flow.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";

const RETIRED_BODY = {
  detail: {
    error: "endpoint_retired",
    message:
      "POST /api/v1/upload has been retired. Use POST /api/drafts " +
      "+ POST /api/drafts/{id}/media + PATCH /api/drafts/{id} " +
      "+ POST /api/drafts/{id}/publish instead. Upgrade " +
      "@localpulse/cli to 1.0.0 or later.",
  },
} as const;

export function registerUploadGoneRoute(app: Hono<AppEnv>): void {
  app.post("/api/v1/upload", () => {
    return new Response(JSON.stringify(RETIRED_BODY), {
      status: 410,
      headers: { "Content-Type": "application/json; charset=utf-8" },
    });
  });
}

export { RETIRED_BODY as UPLOAD_RETIRED_BODY };
