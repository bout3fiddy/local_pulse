/**
 * `/favicon.ico` returns 204 with an empty body, mirroring Python's
 * `static_routes.py`.
 */

import { describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../src/app/createApp";
import { registerStaticRoutes } from "../../src/routes/static";

describe("registerStaticRoutes", () => {
  test("GET /favicon.ico → 204 no-content", async () => {
    const app = new Hono<AppEnv>();
    registerStaticRoutes(app);
    const res = await app.request("/favicon.ico");
    expect(res.status).toBe(204);
    const text = await res.text();
    expect(text).toBe("");
  });
});
