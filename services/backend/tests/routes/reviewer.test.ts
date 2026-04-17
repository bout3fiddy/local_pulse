/**
 * Reviewer route tests.
 *
 * - `isReviewerAllowed` / `requireReviewer` — pure allowlist unit tests.
 * - `GET /api/reviewer/status` — returns `{ is_reviewer: bool }` based on
 *   the LOCAL_MODE bypass user vs `REVIEWER_ALLOWED_EMAILS`.
 * - `POST /api/reviewer/feedback` — validation-error path (422) and
 *   non-reviewer rejection (403). The DB-insert happy path needs a real
 *   Postgres and is exercised in the integration tests marked skippable
 *   on the runner.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import { resetSettingsForTesting } from "../../src/config/env";
import { resetBypassWarningForTesting } from "../../src/auth/bypass";
import { registerReviewerRoutes } from "../../src/routes/reviewer";
import {
  isReviewerAllowed,
  requireReviewer,
} from "../../src/services/reviewer";
import { EmailAllowlistError } from "../../src/shared/email-allowlist";
import type { AppEnv } from "../../src/app/createApp";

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
    OBSERVABILITY_PROVIDER: "noop",
    SITE_URL: "http://localhost:8000",
  });
});

afterEach(() => {
  setEnv({
    LOCAL_MODE: undefined,
    AUTH_BYPASS: undefined,
    AUTH_BYPASS_IN_TESTS: undefined,
    AUTH_BYPASS_USER_EMAIL: undefined,
    AUTH_BYPASS_USER_ID: undefined,
    AUTH_BYPASS_TOKEN: undefined,
    REVIEWER_ALLOWED_EMAILS: undefined,
  });
});

describe("reviewer allowlist", () => {
  test("unset allowlist → isReviewerAllowed returns false, requireReviewer throws 503", () => {
    setEnv({
      ENVIRONMENT: "test",
      OBSERVABILITY_PROVIDER: "noop",
      SITE_URL: "http://localhost:8000",
    });
    expect(isReviewerAllowed("foo@example.com")).toBe(false);
    expect(() => requireReviewer("foo@example.com")).toThrow(
      EmailAllowlistError,
    );
  });

  test("explicit email allowed", () => {
    setEnv({
      ENVIRONMENT: "test",
      OBSERVABILITY_PROVIDER: "noop",
      SITE_URL: "http://localhost:8000",
      REVIEWER_ALLOWED_EMAILS: "foo@example.com,bar@example.com",
    });
    expect(isReviewerAllowed("FOO@example.com")).toBe(true);
    expect(isReviewerAllowed("baz@example.com")).toBe(false);
  });

  test("wildcard opens access for all authenticated users", () => {
    setEnv({
      ENVIRONMENT: "test",
      OBSERVABILITY_PROVIDER: "noop",
      SITE_URL: "http://localhost:8000",
      REVIEWER_ALLOWED_EMAILS: "*",
    });
    expect(isReviewerAllowed("anyone@example.com")).toBe(true);
  });
});

describe("GET /api/reviewer/status", () => {
  function bypassApp(): Hono<AppEnv> {
    setEnv({
      ENVIRONMENT: "test",
      OBSERVABILITY_PROVIDER: "noop",
      SITE_URL: "http://localhost:8000",
      LOCAL_MODE: "true",
      AUTH_BYPASS: "true",
      AUTH_BYPASS_IN_TESTS: "true",
      AUTH_BYPASS_USER_EMAIL: "dev@example.com",
      AUTH_BYPASS_USER_ID: "00000000-0000-0000-0000-000000000111",
      AUTH_BYPASS_TOKEN: "dev-token",
      REVIEWER_ALLOWED_EMAILS: "dev@example.com",
    });
    const app = new Hono<AppEnv>();
    registerReviewerRoutes(app);
    return app;
  }

  test("returns is_reviewer:true for allow-listed bypass user", async () => {
    const app = bypassApp();
    const res = await app.request("/api/reviewer/status");
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ is_reviewer: true });
  });

  test("returns is_reviewer:false without throwing for non-allowed user", async () => {
    setEnv({
      ENVIRONMENT: "test",
      OBSERVABILITY_PROVIDER: "noop",
      SITE_URL: "http://localhost:8000",
      LOCAL_MODE: "true",
      AUTH_BYPASS: "true",
      AUTH_BYPASS_IN_TESTS: "true",
      AUTH_BYPASS_USER_EMAIL: "dev@example.com",
      AUTH_BYPASS_USER_ID: "00000000-0000-0000-0000-000000000111",
      AUTH_BYPASS_TOKEN: "dev-token",
      REVIEWER_ALLOWED_EMAILS: "someone-else@example.com",
    });
    const app = new Hono<AppEnv>();
    registerReviewerRoutes(app);
    const res = await app.request("/api/reviewer/status");
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ is_reviewer: false });
  });

  test("401 when unauthenticated (no bypass, no token)", async () => {
    const app = new Hono<AppEnv>();
    registerReviewerRoutes(app);
    const res = await app.request("/api/reviewer/status");
    expect(res.status).toBe(401);
  });
});

describe("POST /api/reviewer/feedback", () => {
  test("422 when body omits required fields", async () => {
    setEnv({
      ENVIRONMENT: "test",
      OBSERVABILITY_PROVIDER: "noop",
      SITE_URL: "http://localhost:8000",
      LOCAL_MODE: "true",
      AUTH_BYPASS: "true",
      AUTH_BYPASS_IN_TESTS: "true",
      AUTH_BYPASS_USER_EMAIL: "dev@example.com",
      AUTH_BYPASS_USER_ID: "00000000-0000-0000-0000-000000000111",
      AUTH_BYPASS_TOKEN: "dev-token",
      REVIEWER_ALLOWED_EMAILS: "dev@example.com",
    });
    const app = new Hono<AppEnv>();
    registerReviewerRoutes(app);
    const res = await app.request("/api/reviewer/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ comment: "hi" }),
    });
    expect(res.status).toBe(422);
  });

  test("403 when caller isn't in the allowlist", async () => {
    setEnv({
      ENVIRONMENT: "test",
      OBSERVABILITY_PROVIDER: "noop",
      SITE_URL: "http://localhost:8000",
      LOCAL_MODE: "true",
      AUTH_BYPASS: "true",
      AUTH_BYPASS_IN_TESTS: "true",
      AUTH_BYPASS_USER_EMAIL: "dev@example.com",
      AUTH_BYPASS_USER_ID: "00000000-0000-0000-0000-000000000111",
      AUTH_BYPASS_TOKEN: "dev-token",
      REVIEWER_ALLOWED_EMAILS: "somebody-else@example.com",
    });
    const app = new Hono<AppEnv>();
    registerReviewerRoutes(app);
    const payload = {
      page_url: "https://x.example.com/event/foo",
      element_selector: null,
      element_tag: null,
      element_text: null,
      click_x: 10,
      click_y: 20,
      viewport_width: 100,
      viewport_height: 100,
      comment: "looks off",
    };
    const res = await app.request("/api/reviewer/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    expect(res.status).toBe(403);
    const body = (await res.json()) as { detail: string };
    expect(body.detail).toBe(
      "Reviewer access is not enabled for this account",
    );
  });
});
