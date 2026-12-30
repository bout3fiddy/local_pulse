/**
 * `POST /api/count` — add one to an anonymous daily total.
 *
 * Browsers call it with `navigator.sendBeacon` and ignore the answer, so
 * crawlers and other sites get the same 204 without being counted.
 */

import type { Hono } from "hono";

import { CountRequestSchema, isBot, type CountRequest } from "@localpulse/api-contracts";

import type { AppEnv } from "../app/createApp";
import { getPool, type PostgresClient } from "../db/pool";
import { validateBody } from "../middleware/validate";
import { recordCount } from "../services/counts/record";

export function registerCountRoutes(
  app: Hono<AppEnv>,
  getSql: () => PostgresClient = getPool,
): void {
  app.post("/api/count", validateBody(CountRequestSchema), async (c) => {
    const site = c.req.header("sec-fetch-site");
    const fromOtherSite = site !== undefined && site !== "same-origin";
    if (!fromOtherSite && !isBot(c.req.header("user-agent"))) {
      await recordCount(getSql(), c.get("validatedBody") as CountRequest);
    }
    return c.body(null, 204);
  });
}
