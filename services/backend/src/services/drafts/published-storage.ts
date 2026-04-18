/**
 * Published-poster storage URL helpers — canonical home (WP-08).
 *
 * The public-runtime poster read path (WP-07) and the publish pipeline
 * (WP-09/10) both need to resolve stored poster paths into a public CDN
 * URL (or a local `/api/posters/<key>` fallback). Historically the helper
 * lived under `services/events/poster-url.ts`, co-located with its only
 * consumer. WP-08 makes this the canonical shared home so subsequent WPs
 * import from one place.
 *
 * Narrow surface (what other WPs import):
 *   - `buildPublishedUrl`       → file path → public URL (or "")
 *   - `isPublishedObject`       → http(s) URL → bool (allowlist check)
 *   - `normalizePublicBaseUrl`  → tidy a configured base URL
 *   - `allowedPublicBaseUrls`   → dedup + normalize settings values
 */

import { getSettings } from "../../config/env";
import {
  normalizeStorageKey,
  StorageKeyError,
} from "../../shared/path-utils";

export const LOCAL_POSTER_ROUTE_PREFIX = "/api/posters";

/**
 * Normalize a public base URL: enforce http(s), strip trailing slash,
 * drop query/hash. Returns null on malformed input.
 */
export function normalizePublicBaseUrl(raw: string): string | null {
  try {
    const url = new URL(raw.trim());
    if (!/^https?:$/.test(url.protocol)) return null;
    url.pathname = url.pathname.replace(/\/+$/, "");
    url.search = "";
    url.hash = "";
    // URL.toString() re-adds a trailing slash when pathname is empty;
    // normalize both representations.
    return url.toString().replace(/\/$/, "");
  } catch {
    return null;
  }
}

/**
 * Return the deduplicated + normalized list of configured public base
 * URLs. Order is load-bearing: the dedicated poster CDN / custom domain
 * (`POSTER_CDN_PUBLIC_URL`) comes first so `buildPublishedUrl()` —
 * which always picks `bases[0]` — emits CDN-hosted links when both are
 * configured. The raw R2 public URL stays in the allowlist for
 * backwards compatibility with links that were minted before the CDN
 * override existed (see `isPublishedObject`).
 */
export function allowedPublicBaseUrls(): string[] {
  const settings = getSettings();
  const out: string[] = [];
  const seen = new Set<string>();
  for (const candidate of [
    settings.r2.posterCdnPublicUrl,
    settings.r2.publicUrl,
  ]) {
    if (!candidate) continue;
    const normalized = normalizePublicBaseUrl(candidate);
    if (!normalized || seen.has(normalized)) continue;
    seen.add(normalized);
    out.push(normalized);
  }
  return out;
}

/** True when `publicUrl` is served from an allowlisted public base. */
export function isPublishedObject(
  publicUrl: string,
  bases: readonly string[],
): boolean {
  if (!publicUrl) return false;
  try {
    const parsed = new URL(publicUrl);
    if (!/^https?:$/.test(parsed.protocol)) return false;
    const candidatePath = parsed.pathname.replace(/\/+$/, "");
    for (const base of bases) {
      const b = new URL(base);
      if (
        parsed.protocol !== b.protocol ||
        parsed.host.toLowerCase() !== b.host.toLowerCase()
      ) {
        continue;
      }
      const basePath = b.pathname.replace(/\/+$/, "");
      if (
        !basePath ||
        candidatePath === basePath ||
        candidatePath.startsWith(`${basePath}/`)
      ) {
        return true;
      }
    }
  } catch {
    return false;
  }
  return false;
}

/**
 * Resolve a stored poster path into a public URL or runtime route.
 *
 * - Hosted http(s) URLs must match an allowlisted public base; otherwise
 *   return "" (caller decides how to surface the "hidden" state).
 * - Bare object keys become `{public_base}/<key>` when a public base is
 *   configured; otherwise fall back to `/api/posters/<key>` for local dev.
 */
export function buildPublishedUrl(
  filePath: string | null | undefined,
): string {
  if (!filePath) return "";

  const bases = allowedPublicBaseUrls();

  if (/^https?:\/\//i.test(filePath)) {
    return isPublishedObject(filePath, bases) ? filePath : "";
  }

  let safeKey: string;
  try {
    const posterStorageDir = getSettings().media.posterStorageDir.replace(
      /\/+$/,
      "",
    );
    let candidate = filePath.replace(/\\/g, "/").replace(/^\/+/, "");
    if (posterStorageDir && candidate.startsWith(`${posterStorageDir}/`)) {
      candidate = candidate.slice(posterStorageDir.length + 1);
    }
    safeKey = normalizeStorageKey(candidate);
  } catch (err) {
    if (err instanceof StorageKeyError) return "";
    return "";
  }

  if (bases.length > 0) {
    return `${bases[0]}/${safeKey}`;
  }
  return `${LOCAL_POSTER_ROUTE_PREFIX}/${safeKey}`;
}
