/**
 * `/.well-known/localpulse/event-schema.json` — JSON Schema for the
 * `EventDraftData` payload that `localpulse publish` and the draft autosave
 * endpoint accept.
 *
 * Generated once at module load via `toToolInputSchema()` (the same Zod →
 * JSON-Schema projection MCP `tools/list` uses) so the contract pinned here
 * cannot drift from the schema the publish path actually validates against.
 */

import type { Hono } from "hono";

import { EventDraftDataSchema } from "@localpulse/api-contracts";

import type { AppEnv } from "../../../../app/createApp";
import { SEO_CACHE_CONTROL } from "../../../../config/constants";
import { toToolInputSchema } from "../../../../services/mcp/schema-export";

const EVENT_SCHEMA_BODY = JSON.stringify(toToolInputSchema(EventDraftDataSchema));

export function registerLocalpulseEventSchemaRoute(app: Hono<AppEnv>): void {
  app.get("/.well-known/localpulse/event-schema.json", () => {
    return new Response(EVENT_SCHEMA_BODY, {
      status: 200,
      headers: {
        "Content-Type": "application/schema+json",
        "Cache-Control": SEO_CACHE_CONTROL,
      },
    });
  });
}
