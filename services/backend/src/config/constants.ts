/**
 * Shared cache-header constants. Keep this file free of runtime
 * dependencies so handlers can import it cheaply. Database/query caps
 * live in `src/db/queries/events-constants.ts`.
 */

const STATIC_CACHE_MAX_AGE_SECONDS = 31_536_000;
export const STATIC_CACHE_CONTROL = `public, max-age=${STATIC_CACHE_MAX_AGE_SECONDS}, immutable`;
export const HTML_CACHE_CONTROL = "no-store";
export const SERVICE_WORKER_CACHE_CONTROL = "no-cache";
// PWA install assets (manifest + apple-touch / android icons) live at fixed
// root URLs because the manifest spec and `<link rel="apple-touch-icon">`
// reference them by name. Build-time fingerprinting isn't possible, so a
// long immutable cache would mask icon/theme updates from installed PWAs
// across deploys. Force revalidation, matching /sw.js semantics.
export const PWA_ASSET_CACHE_CONTROL = "no-cache";

export const SEO_CACHE_CONTROL = "public, max-age=300, stale-while-revalidate=3600";
