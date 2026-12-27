/**
 * Method-preserving redirect for paths that end with `/` (except the root
 * `/`). GET/HEAD use 301 so browsers/proxies can cache the move; write
 * verbs (POST/PATCH/PUT/DELETE) use 308 so clients replay the method +
 * body against the canonical URL instead of downgrading to GET.
 *
 * `Location` is relative: TLS ends at the proxy, so `c.req.url` is `http://`
 * in production and an absolute URL would send visitors off https. Leading
 * slashes are collapsed so `//host/` cannot become a redirect to `host`.
 */

import type { MiddlewareHandler } from "hono";

const CACHEABLE_METHODS = new Set(["GET", "HEAD"]);

export function trailingSlashRedirect(): MiddlewareHandler {
  return async (c, next) => {
    const path = c.req.path;
    if (path.length > 1 && path.endsWith("/")) {
      const url = new URL(c.req.url);
      const target = url.pathname
        .replace(/\/+$/, "")
        .replace(/^[/\\]+/, "/") || "/";
      const status = CACHEABLE_METHODS.has(c.req.method.toUpperCase())
        ? 301
        : 308;
      return c.redirect(target + url.search, status);
    }
    await next();
  };
}
