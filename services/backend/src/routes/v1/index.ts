/**
 * Aggregate registrar for the `/api/v1/*` surface (ingestion-side CLI
 * routes + legacy 410 stub).
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { registerRunStatusRoute } from "./runs";
import { registerTokenVerifyRoute } from "./token-verify";
import { registerUploadGoneRoute } from "./upload";
import { registerV1HealthRoute } from "./health";

export function registerV1Routes(app: Hono<AppEnv>): Hono<AppEnv> {
  registerTokenVerifyRoute(app);
  registerRunStatusRoute(app);
  registerUploadGoneRoute(app);
  registerV1HealthRoute(app);
  return app;
}
