/**
 * `/.well-known/localpulse/audit-checks.json` — the editorial audit
 * categories the CLI runs before publish (blocking) and on drafts-create
 * (warn-only). Mirrors `AUDIT_CHECKS` + the surrounding human-prose
 * descriptions so an agent can pre-validate without installing the CLI.
 */

import type { Hono } from "hono";

import {
  AUDIT_CHECKS,
  AUDIT_DESCRIPTION,
  AUDIT_EXAMPLE,
  AUDIT_JSON_NOTE,
  PUBLISH_MEDIA_TYPES,
  PUBLISH_QUALITY_TIPS,
} from "@localpulse/api-contracts/docs";

import type { AppEnv } from "../../../../app/createApp";

const AUDIT_CHECKS_CACHE_CONTROL = "public, max-age=300, stale-while-revalidate=3600";

const BODY = JSON.stringify({
  description: AUDIT_DESCRIPTION,
  json_note: AUDIT_JSON_NOTE,
  checks: AUDIT_CHECKS,
  quality_tips: PUBLISH_QUALITY_TIPS,
  media_types: PUBLISH_MEDIA_TYPES,
  example_findings_text: AUDIT_EXAMPLE,
});

export function registerLocalpulseAuditChecksRoute(app: Hono<AppEnv>): void {
  app.get("/.well-known/localpulse/audit-checks.json", () => {
    return new Response(BODY, {
      status: 200,
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": AUDIT_CHECKS_CACHE_CONTROL,
      },
    });
  });
}
