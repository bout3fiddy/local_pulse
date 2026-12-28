/**
 * `/llms.txt` — plain-text agent discovery entry point.
 *
 * Reuses `buildHomepageMarkdown` so `/llms.txt` and `GET /` with
 * `Accept: text/markdown` stay in lock-step.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { getSettings } from "../../config/env";
import { recordAgentSurface } from "../../services/counts/record";
import { buildHomepageMarkdown } from "../../services/seo/homepage-markdown";

const LLMS_TXT_CACHE_CONTROL = "public, max-age=3600";

export function registerLlmsTxtRoute(app: Hono<AppEnv>): void {
  app.get("/llms.txt", () => {
    recordAgentSurface("llms_txt");
    const body = buildHomepageMarkdown(getSettings().services.siteUrl);
    return new Response(body, {
      status: 200,
      headers: {
        "Content-Type": "text/plain; charset=utf-8",
        "Cache-Control": LLMS_TXT_CACHE_CONTROL,
      },
    });
  });
}
