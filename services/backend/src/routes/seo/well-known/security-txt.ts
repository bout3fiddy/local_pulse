/**
 * `/.well-known/security.txt` — RFC 9116 vulnerability disclosure metadata.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../../app/createApp";
import { getSettings } from "../../../config/env";
import { toAbsoluteUrl } from "../../../services/seo/url";

const SECURITY_TXT_CACHE_CONTROL = "public, max-age=86400";
const SECURITY_CONTACT = "mailto:fiddyresearch@gmail.com";
const SECURITY_EXPIRES = "2027-12-29T00:00:00.000Z";

export function buildSecurityTxt(siteUrl: string): string {
  const canonical = toAbsoluteUrl("/.well-known/security.txt", siteUrl);
  return [
    `Contact: ${SECURITY_CONTACT}`,
    `Expires: ${SECURITY_EXPIRES}`,
    "Preferred-Languages: en, nl",
    `Canonical: ${canonical}`,
    "",
  ].join("\n");
}

export function registerSecurityTxtRoute(app: Hono<AppEnv>): void {
  app.get("/.well-known/security.txt", () => {
    const body = buildSecurityTxt(getSettings().services.siteUrl);
    return new Response(body, {
      status: 200,
      headers: {
        "Content-Type": "text/plain; charset=utf-8",
        "Cache-Control": SECURITY_TXT_CACHE_CONTROL,
      },
    });
  });
}
