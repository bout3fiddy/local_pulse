/**
 * `GET /sw.js` — service worker.
 *
 * Port of `main.py:frontend_service_worker`. Serves the Vite-built
 * `sw.js` from the frontend dist with `Cache-Control: no-cache` so
 * browsers always revalidate.
 */

import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { SERVICE_WORKER_CACHE_CONTROL } from "../../config/constants";
import { getSettings } from "../../config/env";

export function registerServiceWorkerRoute(app: Hono<AppEnv>): void {
  app.get("/sw.js", () => {
    const distDir = getSettings().services.frontendDistDir;
    const swPath = join(distDir, "sw.js");
    if (!existsSync(swPath)) {
      return new Response(
        JSON.stringify({ detail: "Service worker not found" }),
        {
          status: 404,
          headers: { "Content-Type": "application/json; charset=utf-8" },
        },
      );
    }
    const body = readFileSync(swPath);
    return new Response(body, {
      status: 200,
      headers: {
        "Content-Type": "text/javascript; charset=utf-8",
        "Cache-Control": SERVICE_WORKER_CACHE_CONTROL,
      },
    });
  });
}
