/**
 * Auth configuration routes. Port of
 * `src/local_pulse/public_runtime/api/auth_routes.py`.
 *
 * Single endpoint, `GET /api/auth/config`, returning the provider +
 * bypass fields for frontend clients. No DB read.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../app/createApp";
import { getAuthConfigPayload } from "../services/auth-config";

export function registerAuthRoutes(app: Hono<AppEnv>): void {
  app.get("/api/auth/config", (c) => c.json(getAuthConfigPayload()));
}
