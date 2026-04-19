/**
 * `/.well-known/localpulse/event-example.json` — minimal valid
 * `EventDraftData` payload that passes both schema validation and the
 * editorial audit. A copy-paste starting point for agents.
 *
 * The body is generated relative to the request time so the datetime
 * range never rots into the past.
 */

import type { Hono } from "hono";

import { buildEventExample } from "@localpulse/api-contracts/docs";

import type { AppEnv } from "../../../../app/createApp";
import { SEO_CACHE_CONTROL } from "../../../../config/constants";

export function registerLocalpulseEventExampleRoute(app: Hono<AppEnv>): void {
  app.get("/.well-known/localpulse/event-example.json", () => {
    return new Response(JSON.stringify(buildEventExample()), {
      status: 200,
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": SEO_CACHE_CONTROL,
      },
    });
  });
}
