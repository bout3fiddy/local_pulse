/**
 * IndexNow key-file route.
 *
 * Port of `seo_routes.py:indexnow_key_file`. The route path is derived
 * from `INDEXNOW_KEY_PATH` (defaults to `/indexnow-key.txt`); the body
 * is the configured `INDEXNOW_KEY` followed by a newline. When no key
 * is configured the route still mounts but returns 404 so local dev
 * and tests don't leak a dummy key.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { getIndexNowKey, getIndexNowKeyPath } from "../../services/seo/indexnow";

const INDEXNOW_KEY_CACHE_CONTROL = "public, max-age=300";

export function registerIndexNowRoute(app: Hono<AppEnv>): void {
  const keyPath = getIndexNowKeyPath();
  app.get(keyPath, (c) => {
    const key = getIndexNowKey();
    if (!key) return c.json({ detail: "Not found" }, 404);
    return new Response(`${key}\n`, {
      status: 200,
      headers: {
        "Content-Type": "text/plain; charset=utf-8",
        "Cache-Control": INDEXNOW_KEY_CACHE_CONTROL,
      },
    });
  });
}
