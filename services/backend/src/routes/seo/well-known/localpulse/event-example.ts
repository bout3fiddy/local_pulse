/**
 * `/.well-known/localpulse/event-example.json` — minimal valid
 * `EventDraftData` payload that passes both schema validation and the
 * editorial audit. A copy-paste starting point for agents.
 */

import type { Hono } from "hono";

import { EVENT_EXAMPLE } from "@localpulse/api-contracts/docs";

import type { AppEnv } from "../../../../app/createApp";

const EVENT_EXAMPLE_CACHE_CONTROL = "public, max-age=300, stale-while-revalidate=3600";

const BODY = JSON.stringify(EVENT_EXAMPLE);

export function registerLocalpulseEventExampleRoute(app: Hono<AppEnv>): void {
  app.get("/.well-known/localpulse/event-example.json", () => {
    return new Response(BODY, {
      status: 200,
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": EVENT_EXAMPLE_CACHE_CONTROL,
      },
    });
  });
}
