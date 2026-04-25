/**
 * `GET /api/v1/token/verify` — CLI bearer token verification.
 *
 * Returns `{ authenticated: true, email }` when the Authorization header
 * parses and resolves through `authRequired`. Both fields are emitted so
 * old CLI installs keep parsing the response.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { authRequired } from "../../middleware/auth";
import { AuthErrorMessages } from "../../shared/error-messages";
import { simpleError } from "../../shared/error-responses";

export function registerTokenVerifyRoute(app: Hono<AppEnv>): void {
  app.get("/api/v1/token/verify", authRequired(), (c) => {
    const user = c.get("user");
    if (!user) return c.json(simpleError(AuthErrorMessages.NOT_AUTHENTICATED), 401);
    return c.json({ authenticated: true, email: user.email }, 200);
  });
}
