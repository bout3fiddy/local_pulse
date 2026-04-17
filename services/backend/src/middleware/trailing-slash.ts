/**
 * 301 redirect for paths that end with `/` (except the root `/`).
 * Matches FastAPI's default `redirect_slashes=True`.
 */

import type { MiddlewareHandler } from "hono";

export function trailingSlashRedirect(): MiddlewareHandler {
  return async (c, next) => {
    const path = c.req.path;
    if (path.length > 1 && path.endsWith("/")) {
      const url = new URL(c.req.url);
      url.pathname = path.replace(/\/+$/, "") || "/";
      return c.redirect(url.toString(), 301);
    }
    await next();
  };
}
