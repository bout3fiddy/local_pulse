import type { MiddlewareHandler } from "hono";

import {
  attachBypassIfActive,
  extractBearer,
  handleAuthError,
  resolveUser,
} from "./resolve";

/** Middleware that requires a valid bearer token. */
export function authRequired(): MiddlewareHandler {
  return async (c, next) => {
    if (attachBypassIfActive(c)) {
      await next();
      return;
    }
    const parsed = extractBearer(c);
    if (!parsed.ok) return parsed.response;
    try {
      const user = await resolveUser(parsed.token);
      c.set("user", user);
    } catch (err) {
      return handleAuthError(c, err);
    }
    await next();
  };
}

/** Middleware that attaches user when the token is valid; proceeds otherwise. */
export function authOptional(): MiddlewareHandler {
  return async (c, next) => {
    if (attachBypassIfActive(c)) {
      await next();
      return;
    }
    // Missing or malformed bearer → proceed as anonymous. extractBearer
    // builds a 401 response we discard here; the allocation is
    // negligible and dropping it would require duplicating the header
    // parse.
    const parsed = extractBearer(c);
    if (!parsed.ok) {
      c.set("user", null);
      await next();
      return;
    }
    try {
      const user = await resolveUser(parsed.token);
      c.set("user", user);
    } catch {
      c.set("user", null);
    }
    await next();
  };
}
