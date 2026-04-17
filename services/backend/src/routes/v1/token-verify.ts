/**
 * `GET /api/v1/token/verify` — CLI bearer token verification.
 *
 * Port of `ingestion/api/routes.py::verify_cli_token`. Returns
 * `{ authenticated: true, email }` when the Authorization header parses +
 * resolves through `authRequired`, matching Python's
 * `TokenVerificationResponse` (Pydantic emits `authenticated: true`
 * alongside `email` — mirror both fields so old CLI installs keep parsing).
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { authRequired } from "../../middleware/auth";
import { simpleError } from "../../shared/error-responses";

export function registerTokenVerifyRoute(app: Hono<AppEnv>): void {
  app.get("/api/v1/token/verify", authRequired(), (c) => {
    const user = c.get("user");
    if (!user) return c.json(simpleError("Not authenticated"), 401);
    return c.json({ authenticated: true, email: user.email }, 200);
  });
}
