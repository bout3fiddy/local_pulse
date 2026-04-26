/**
 * `/.well-known/localpulse/event-schema.json` — JSON Schema for the
 * `EventDraftData` payload that `localpulse events publish` and the draft autosave
 * endpoint accept.
 *
 * Generated via `toToolJsonSchema()` (the same Zod → JSON-Schema projection
 * MCP `tools/list` uses) and then augmented with the editorial-audit surface:
 *
 *   - top-level `x-localpulse-audit`: summary of the audit gate + absolute
 *     URLs to `audit-checks.json` and `charter.md` so a naive agent that
 *     reads only this schema can still build a payload the publish audit
 *     accepts.
 *   - per-property `x-localpulse-audit-required`: `true` for always-required
 *     fields, or the OR-group id (e.g. `"description|description_paragraphs"`)
 *     for one-of pairs.
 *
 * Memoized per `siteUrl` so repeated requests don't re-annotate.
 */

import type { Hono } from "hono";

import { EventDraftDataSchema } from "@localpulse/api-contracts";
import {
  annotatePropertiesWithAudit,
  buildAuditAnnotationSummary,
} from "@localpulse/api-contracts/docs";

import type { AppEnv } from "../../../../app/createApp";
import { SEO_CACHE_CONTROL } from "../../../../config/constants";
import { getSettings } from "../../../../config/env";
import { toToolJsonSchema } from "../../../../services/mcp/schema-export";
import { toAbsoluteUrl } from "../../../../services/seo/url";

const bodyBySiteUrl = new Map<string, string>();

export function buildEventSchemaBody(siteUrl: string): string {
  const cached = bodyBySiteUrl.get(siteUrl);
  if (cached) return cached;
  const base = toToolJsonSchema(EventDraftDataSchema);
  const properties =
    typeof base.properties === "object" && base.properties !== null
      ? (base.properties as Record<string, unknown>)
      : {};
  const annotated = annotatePropertiesWithAudit(properties);
  const summary = buildAuditAnnotationSummary({
    auditUrl: toAbsoluteUrl("/.well-known/localpulse/audit-checks.json", siteUrl),
    charterUrl: toAbsoluteUrl("/.well-known/localpulse/charter.md", siteUrl),
  });
  const body = JSON.stringify({
    ...base,
    properties: annotated,
    "x-localpulse-audit": summary,
  });
  bodyBySiteUrl.set(siteUrl, body);
  return body;
}

export function registerLocalpulseEventSchemaRoute(app: Hono<AppEnv>): void {
  app.get("/.well-known/localpulse/event-schema.json", () => {
    return new Response(buildEventSchemaBody(getSettings().services.siteUrl), {
      status: 200,
      headers: {
        "Content-Type": "application/schema+json",
        "Cache-Control": SEO_CACHE_CONTROL,
      },
    });
  });
}
