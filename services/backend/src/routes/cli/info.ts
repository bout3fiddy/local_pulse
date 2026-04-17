/**
 * `GET /api/cli/info` — static metadata for the CLI surface.
 *
 * Port of `public_runtime/api/cli_read_routes.py::get_cli_info`. Public,
 * no auth. WP-01 removed the `ingest_directives_version` field; keep the
 * payload lean so installed CLI clients keep parsing the body with the
 * shipped `parseCliInfoResult`.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { getSettings } from "../../config/env";
import { toAbsoluteUrl } from "../../services/seo/url";

export const CLI_API_VERSION = "v1" as const;

export interface CliInfoPayload {
  readonly version: typeof CLI_API_VERSION;
  readonly mode: "read_write";
  readonly surface: "rest";
  readonly links: {
    readonly onboarding_url: string;
    readonly website_url: string;
  };
}

export function buildCliInfoPayload(): CliInfoPayload {
  const siteUrl = getSettings().services.siteUrl;
  return {
    version: CLI_API_VERSION,
    mode: "read_write",
    surface: "rest",
    links: {
      onboarding_url: toAbsoluteUrl("/dev", siteUrl),
      website_url: toAbsoluteUrl("/", siteUrl),
    },
  };
}

export function registerCliInfoRoute(app: Hono<AppEnv>): void {
  app.get("/api/cli/info", (c) => c.json(buildCliInfoPayload(), 200));
}
