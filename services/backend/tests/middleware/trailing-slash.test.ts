/**
 * Regression tests for `trailingSlashRedirect`.
 *
 * HTTP clients follow 301 responses by switching the method to GET and
 * dropping the body, which breaks write verbs. The middleware must emit
 * 308 for non-cacheable methods so the canonical URL receives the
 * original method and body.
 */

import { describe, expect, test } from "bun:test";
import { Hono } from "hono";

import { trailingSlashRedirect } from "../../src/middleware/trailing-slash";

function buildApp(): Hono {
  const app = new Hono();
  app.use("*", trailingSlashRedirect());
  app.all("/ok", (c) => c.json({ ok: true }));
  app.all("/api/events/:id", (c) =>
    c.json({ id: c.req.param("id"), method: c.req.method }),
  );
  return app;
}

describe("trailingSlashRedirect", () => {
  test("GET uses 301 (cacheable, safe to rewrite to GET)", async () => {
    const res = await buildApp().request("/ok/", {
      method: "GET",
      redirect: "manual",
    });
    expect(res.status).toBe(301);
    expect(res.headers.get("location")?.endsWith("/ok")).toBe(true);
  });

  test("Location is relative so https survives the proxy; query is kept", async () => {
    const res = await buildApp().request("http://localpulse.nl/ok/?a=1", {
      redirect: "manual",
    });
    expect(res.headers.get("location")).toBe("/ok?a=1");
  });

  test("a leading `//host` cannot redirect off-site", async () => {
    const res = await buildApp().request("http://localpulse.nl//evil.test/", {
      redirect: "manual",
    });
    expect(res.headers.get("location")).toBe("/evil.test");
  });

  test("HEAD uses 301", async () => {
    const res = await buildApp().request("/ok/", {
      method: "HEAD",
      redirect: "manual",
    });
    expect(res.status).toBe(301);
  });

  for (const method of ["POST", "PATCH", "PUT", "DELETE"]) {
    test(`${method} uses 308 so the client replays method + body`, async () => {
      const res = await buildApp().request("/ok/", {
        method,
        redirect: "manual",
      });
      expect(res.status).toBe(308);
    });
  }

  test("root `/` is not redirected", async () => {
    const app = new Hono();
    app.use("*", trailingSlashRedirect());
    app.get("/", (c) => c.json({ root: true }));
    const res = await app.request("/", { redirect: "manual" });
    expect(res.status).toBe(200);
  });
});
