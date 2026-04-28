/**
 * Security middleware: CORS allow-list, canonical-host redirect, and
 * response security headers with CSP. CSP + canonical target are built
 * once per middleware instance (settings are process-immutable after
 * boot) and reused on every request.
 */

import { cors } from "hono/cors";
import type { MiddlewareHandler } from "hono";

import { getSettings } from "../config/env";

const FRONTEND_R2_PRECONNECT_ORIGIN =
  "https://pub-4d9c6122182048829bce73eacc0b75d1.r2.dev";
const HEALTH_PATH = "/health";

function originFromUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    if (!parsed.protocol || !parsed.hostname) return null;
    return `${parsed.protocol}//${parsed.host}`;
  } catch {
    return null;
  }
}

function uniq(values: Array<string | null | undefined>): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const v of values) {
    if (!v) continue;
    if (seen.has(v)) continue;
    seen.add(v);
    out.push(v);
  }
  return out;
}

function buildCsp(): string {
  const settings = getSettings();
  const authConnect = (settings.hanko.apiUrl ?? "").trim();

  const connectSrcParts = [
    "'self'",
    "blob:",
    "https://*.googleapis.com",
    "https://apis.google.com",
    // Sentry browser SDK posts events to <org-key>.ingest.sentry.io.
    "https://*.ingest.sentry.io",
  ];
  if (authConnect) connectSrcParts.push(authConnect);
  let connectSrc = connectSrcParts.join(" ");

  const extraConnectOrigins = uniq([
    FRONTEND_R2_PRECONNECT_ORIGIN,
    originFromUrl(settings.r2.publicUrl),
    originFromUrl(settings.r2.posterCdnPublicUrl),
  ]);
  if (extraConnectOrigins.length > 0) {
    connectSrc = `${connectSrc} ${extraConnectOrigins.join(" ")}`;
  }
  if (settings.dev.localMode) {
    connectSrc = `${connectSrc} http://localhost:* ws://localhost:* http://127.0.0.1:*`;
  }

  let imgSrc = "'self' data: https: blob:";
  let mediaSrc = "'self' https: blob:";
  if (settings.dev.localMode) {
    imgSrc = `${imgSrc} http://localhost:* http://127.0.0.1:*`;
    mediaSrc = `${mediaSrc} http://localhost:* http://127.0.0.1:*`;
  }

  return (
    "default-src 'self'; " +
    "script-src 'self' 'wasm-unsafe-eval' https://cdnjs.cloudflare.com https://unpkg.com " +
    "https://apis.google.com https://maps.googleapis.com https://cdn.jsdelivr.net; " +
    "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com https://fonts.googleapis.com; " +
    `img-src ${imgSrc}; ` +
    `media-src ${mediaSrc}; ` +
    "frame-src https://open.spotify.com https://w.soundcloud.com https://soundcloud.com https://www.youtube.com " +
    "https://accounts.google.com; " +
    `connect-src ${connectSrc} https://cdnjs.cloudflare.com https://maps.googleapis.com https://cdn.jsdelivr.net; ` +
    "font-src 'self' https://fonts.gstatic.com;"
  );
}

export function securityHeaders(): MiddlewareHandler {
  const csp = buildCsp();
  const localMode = getSettings().dev.localMode;
  return async (c, next) => {
    await next();
    c.res.headers.set("Content-Security-Policy", csp);
    c.res.headers.set("X-Content-Type-Options", "nosniff");
    c.res.headers.set("X-Frame-Options", "SAMEORIGIN");
    c.res.headers.set("Referrer-Policy", "strict-origin-when-cross-origin");
    c.res.headers.set("X-XSS-Protection", "1; mode=block");
    c.res.headers.set(
      "Permissions-Policy",
      "camera=(), microphone=(), geolocation=(), payment=(), usb=(), magnetometer=(), gyroscope=(), accelerometer=()",
    );
    if (!localMode) {
      c.res.headers.set(
        "Strict-Transport-Security",
        "max-age=31536000; includeSubDomains; preload",
      );
    }
  };
}

/**
 * Redirect non-canonical host (e.g. `www.localpulse.nl` → `localpulse.nl`).
 * Skips `/health` so Railway internal probes always succeed. Skipped
 * entirely in local mode.
 */
export function canonicalHost(): MiddlewareHandler {
  const settings = getSettings();
  if (settings.dev.localMode) {
    return async (_c, next) => {
      await next();
    };
  }
  const canonical = new URL(settings.services.siteUrl);
  const canonicalHostValue = canonical.hostname;
  const canonicalScheme = canonical.protocol.replace(":", "") || "https";

  return async (c, next) => {
    if (c.req.path === HEALTH_PATH) {
      await next();
      return;
    }
    const requestHost = (c.req.header("host") ?? "").split(":")[0].toLowerCase();
    if (canonicalHostValue && requestHost && requestHost !== canonicalHostValue) {
      const target = new URL(c.req.url);
      target.hostname = canonicalHostValue;
      target.protocol = `${canonicalScheme}:`;
      return c.redirect(target.toString(), 301);
    }
    await next();
  };
}

/** CORS middleware reading the allow-list from settings. */
export function corsMiddleware(): MiddlewareHandler {
  const origins = getSettings().security.corsOrigins;
  const handler = cors({
    origin: origins.length > 0 ? origins : "*",
    credentials: origins.length > 0,
    allowMethods: ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allowHeaders: ["Authorization", "Content-Type", "X-Requested-With"],
    maxAge: 600,
  });
  return async (c, next) => {
    // `/mcp` has its own hardcoded origin gate (canonical product origin
    // only). Skip the global allowlist for that path so the mcp-specific
    // gate stays authoritative — otherwise a lax or default-`*`
    // CORS_ORIGINS would let preflight succeed from any origin and
    // silently bypass the `/mcp` restriction.
    const path = c.req.path;
    if (path === "/mcp" || path.startsWith("/mcp/")) {
      await next();
      return;
    }
    return handler(c, next);
  };
}
