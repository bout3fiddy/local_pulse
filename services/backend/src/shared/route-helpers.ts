/**
 * Shared route helpers: cache-header JSON envelope + authentication guard
 * shared across every domain route.
 */

import type { Context } from "hono";
import { HTTPException } from "hono/http-exception";

import type { AuthenticatedUser } from "../middleware/auth";
import { simpleError } from "./error-responses";

export interface CachedJsonOptions {
  readonly cacheControl: string;
  readonly status?: number;
}

/**
 * Read `c.get("user")` and 401 when the auth middleware chain didn't
 * populate it. The `authRequired` middleware normally guarantees the
 * value — this guard keeps route handlers honest without re-implementing
 * the 401 envelope in every call site.
 */
export function requireUser(c: Context): AuthenticatedUser {
  const user = c.get("user") as AuthenticatedUser | undefined;
  if (!user) {
    throw new HTTPException(401, {
      res: new Response(JSON.stringify(simpleError("Not authenticated")), {
        status: 401,
        headers: { "Content-Type": "application/json; charset=utf-8" },
      }),
    });
  }
  return user;
}

/**
 * Return a JSON response with a Cache-Control header.
 * Mirrors `json_with_cache` in Python.
 */
export function jsonWithCache<T>(
  c: Context,
  body: T,
  options: CachedJsonOptions,
): Response {
  const init = {
    status: options.status ?? 200,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": options.cacheControl,
    },
  };
  return new Response(JSON.stringify(body), init);
}
