/**
 * Auth middleware behavioral tests that do not require a live DB.
 *
 * The full Hanko verifier + CLI-token DB lookup is exercised in integration
 * tests; here we pin:
 *   - missing Authorization header → 401 with `MISSING_AUTH_HEADER`
 *   - malformed Authorization header → 401 with `INVALID_AUTH_FORMAT`
 *   - authOptional proceeds with `user = null` when no header is present
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import { resetSettingsForTesting } from "../../src/config/env";
import { authOptional, authRequired } from "../../src/middleware/auth";
import { resetBypassWarningForTesting } from "../../src/auth/bypass";
import { AuthErrorMessages } from "../../src/shared/error-messages";

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
  resetBypassWarningForTesting();
}

beforeEach(() => {
  setEnv({
    ENVIRONMENT: "test",
    LOCAL_MODE: "false",
    AUTH_BYPASS: "false",
    HANKO_API_URL: "https://example.hanko.io",
  });
});

afterEach(() => {
  setEnv({
    AUTH_BYPASS: undefined,
    LOCAL_MODE: undefined,
    HANKO_API_URL: undefined,
  });
});

describe("authRequired", () => {
  test("401 when Authorization header missing", async () => {
    const app = new Hono();
    app.get("/protected", authRequired(), (c) => c.json({ ok: true }));
    const res = await app.request("/protected");
    expect(res.status).toBe(401);
    const body = await res.json();
    expect(body).toEqual({
      detail: AuthErrorMessages.MISSING_AUTH_HEADER,
      code: "auth_header_missing",
    });
  });

  test("401 when Authorization header malformed", async () => {
    const app = new Hono();
    app.get("/protected", authRequired(), (c) => c.json({ ok: true }));
    const res = await app.request("/protected", {
      headers: { Authorization: "BadScheme x" },
    });
    expect(res.status).toBe(401);
    const body = await res.json();
    expect(body).toEqual({
      detail: AuthErrorMessages.INVALID_AUTH_FORMAT,
      code: "auth_header_malformed",
    });
  });

  // Regression: HTTP auth scheme names are case-insensitive. Proxies like
  // AWS API Gateway and some CLI libraries lowercase the scheme, so the
  // parser must accept `bearer` / `BEARER` / `Bearer` equivalently.
  test("accepts bearer scheme regardless of casing", async () => {
    const app = new Hono();
    app.get("/protected", authRequired(), (c) => c.json({ ok: true }));
    for (const scheme of ["bearer", "BEARER", "BeArEr"]) {
      const res = await app.request("/protected", {
        headers: { Authorization: `${scheme} not-a-real-token` },
      });
      const body = (await res.json()) as { detail: string };
      // Any casing must pass the extractor — the request then fails at
      // JWT validation (which is fine), but must NOT be rejected as a
      // malformed header.
      expect(body.detail).not.toBe(AuthErrorMessages.INVALID_AUTH_FORMAT);
      expect(body.detail).not.toBe(AuthErrorMessages.MISSING_AUTH_HEADER);
    }
  });
});

describe("authOptional", () => {
  test("proceeds with null user when no header", async () => {
    const app = new Hono<{ Variables: { user: unknown } }>();
    app.get("/r", authOptional(), (c) =>
      c.json({ user: c.get("user") ?? null }),
    );
    const res = await app.request("/r");
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ user: null });
  });

  test("proceeds with null user when header malformed", async () => {
    const app = new Hono<{ Variables: { user: unknown } }>();
    app.get("/r", authOptional(), (c) =>
      c.json({ user: c.get("user") ?? null }),
    );
    const res = await app.request("/r", {
      headers: { Authorization: "Bogus" },
    });
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ user: null });
  });
});

describe("AUTH_BYPASS gate", () => {
  test("bypass attaches synthetic user when LOCAL_MODE + AUTH_BYPASS + AUTH_BYPASS_IN_TESTS", async () => {
    setEnv({
      LOCAL_MODE: "true",
      AUTH_BYPASS: "true",
      AUTH_BYPASS_IN_TESTS: "true",
      AUTH_BYPASS_USER_EMAIL: "dev@example.com",
      AUTH_BYPASS_USER_ID: "11111111-1111-1111-1111-111111111111",
    });
    const app = new Hono<{
      Variables: { user: { email: string; internalUserId: string } | null };
    }>();
    app.get("/r", authRequired(), (c) => c.json(c.get("user")));
    const res = await app.request("/r");
    expect(res.status).toBe(200);
    const body = (await res.json()) as {
      email: string;
      internalUserId: string;
      source: string;
    };
    expect(body.email).toBe("dev@example.com");
    expect(body.source).toBe("bypass");
  });

  test("bypass refused when LOCAL_MODE is off (safety guard)", async () => {
    setEnv({
      LOCAL_MODE: "false",
      AUTH_BYPASS: "true",
      AUTH_BYPASS_IN_TESTS: "true",
    });
    const app = new Hono();
    app.onError((_err, c) => c.json({ detail: "boom" }, 500));
    app.get("/r", authRequired(), (c) => c.json({ ok: true }));
    const res = await app.request("/r");
    expect(res.status).toBe(500);
  });
});
