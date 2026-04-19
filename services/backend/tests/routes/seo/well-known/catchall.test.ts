/**
 * Well-known catch-all — returns 404 JSON for any `/.well-known/*` path
 * not handled by a specific route, preventing the SPA shell from being
 * served for unknown well-known paths (which scanners flag as soft-404).
 */

import { describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../../src/app/createApp";
import { registerWellKnownCatchallRoute } from "../../../../src/routes/seo/well-known/catchall";

describe("GET /.well-known/* (catch-all)", () => {
  test("returns 404 JSON for an unknown well-known path", async () => {
    const app = new Hono<AppEnv>();
    registerWellKnownCatchallRoute(app);
    const res = await app.request("/.well-known/does-not-exist");
    expect(res.status).toBe(404);
    expect(res.headers.get("Content-Type")).toContain("application/json");
    const body = (await res.json()) as Record<string, unknown>;
    expect(body).toEqual({ detail: "Not found" });
  });

  test("returns 404 for nested unknown paths", async () => {
    const app = new Hono<AppEnv>();
    registerWellKnownCatchallRoute(app);
    const res = await app.request("/.well-known/oauth-authorization-server");
    expect(res.status).toBe(404);
    expect(res.headers.get("Content-Type")).toContain("application/json");
  });
});
