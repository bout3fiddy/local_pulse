/**
 * `/.well-known/localpulse/charter.md` — the editorial draft-quality
 * charter, served verbatim. The same text `localpulse drafts guide` prints
 * and the SPA's `/dev` Charter tab renders.
 */

import type { Hono } from "hono";

import { CHARTER_MD } from "@localpulse/api-contracts/docs/charter-text";

import type { AppEnv } from "../../../../app/createApp";

const CHARTER_CACHE_CONTROL = "public, max-age=300, stale-while-revalidate=3600";

export function registerLocalpulseCharterRoute(app: Hono<AppEnv>): void {
  app.get("/.well-known/localpulse/charter.md", () => {
    return new Response(CHARTER_MD, {
      status: 200,
      headers: {
        "Content-Type": "text/markdown; charset=utf-8",
        "Cache-Control": CHARTER_CACHE_CONTROL,
      },
    });
  });
}
