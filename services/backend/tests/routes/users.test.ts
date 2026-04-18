/**
 * `/api/users/*` route tests.
 *
 * Uses the LOCAL_MODE auth bypass so tests can skip JWT/CLI-token wiring
 * and focus on shape fidelity. Postgres is mocked with an in-memory fake
 * that records every tagged-template invocation and returns deterministic
 * rows. The fake is enough for contract tests — WP-14's Dockerized
 * integration pass will run the same routes against real Postgres.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../src/app/createApp";
import { resetSettingsForTesting } from "../../src/config/env";
import { resetBypassWarningForTesting } from "../../src/auth/bypass";
import type { PostgresClient } from "../../src/db/pool";
import { gzipMiddleware } from "../../src/middleware/gzip";
import { registerUserRoutes } from "../../src/routes/users";
import type { AvatarStorageClient } from "../../src/services/users/avatar";

// ---------------------------------------------------------------------------
// Postgres tagged-template fake
// ---------------------------------------------------------------------------

type QueryHandler = (strings: TemplateStringsArray, values: unknown[]) =>
  unknown[] | undefined;

class FakeSql {
  readonly calls: Array<{ query: string; values: unknown[] }> = [];
  private readonly handlers: QueryHandler[] = [];

  tagged(strings: TemplateStringsArray, ...values: unknown[]): Promise<unknown[]> {
    const query = strings.join("?").replace(/\s+/g, " ").trim();
    this.calls.push({ query, values });
    for (const h of this.handlers) {
      const rows = h(strings, values);
      if (rows !== undefined) return Promise.resolve(rows);
    }
    return Promise.resolve([]);
  }

  on(pattern: RegExp, rows: unknown[] | ((values: unknown[]) => unknown[])): void {
    this.handlers.push((strings, values) => {
      const full = strings.join("?");
      if (!pattern.test(full)) return undefined;
      return typeof rows === "function" ? rows(values) : rows;
    });
  }
}

function makeFakeSql(): { sql: PostgresClient; fake: FakeSql } {
  const fake = new FakeSql();
  const sql = ((s: TemplateStringsArray, ...v: unknown[]) => fake.tagged(s, ...v)) as unknown;
  return { sql: sql as PostgresClient, fake };
}

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
}

function buildApp(
  storage: AvatarStorageClient,
  poolAccessor: () => PostgresClient,
): Hono<AppEnv> {
  const app = new Hono<AppEnv>();
  app.use("*", gzipMiddleware());
  registerUserRoutes(app, { storage, poolAccessor });
  return app;
}

const memoryStorage: AvatarStorageClient = {
  async putObject() {},
  async signedGetUrl({ key }) {
    return `https://r2.example/avatars/${key}?sig=TEST`;
  },
};

beforeEach(() => {
  setEnv({
    ENVIRONMENT: "test",
    LOCAL_MODE: "true",
    APP_NAME: "Local Pulse",
    OBSERVABILITY_PROVIDER: "noop",
    SITE_URL: "http://localhost:8000",
    AUTH_BYPASS: "true",
    AUTH_BYPASS_IN_TESTS: "true",
    AUTH_BYPASS_USER_EMAIL: "local-dev@example.com",
    AUTH_BYPASS_USER_ID: "00000000-0000-0000-0000-000000000001",
    AVATAR_BUCKET_NAME: "test-avatars",
    AVATAR_STORAGE_PREFIX: "avatars",
  });
  resetBypassWarningForTesting();
});

afterEach(() => {
  setEnv({
    AUTH_BYPASS: undefined,
    AUTH_BYPASS_IN_TESTS: undefined,
    AUTH_BYPASS_USER_EMAIL: undefined,
    AUTH_BYPASS_USER_ID: undefined,
    AVATAR_BUCKET_NAME: undefined,
    AVATAR_STORAGE_PREFIX: undefined,
  });
});

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("GET /api/users/me", () => {
  test("returns the joined profile with likes + likes_count", async () => {
    const { sql, fake } = makeFakeSql();
    fake.on(/FROM user_profiles\s+WHERE id = /, [
      {
        id: "00000000-0000-0000-0000-000000000001",
        email: "local-dev@example.com",
        display_name: "Dev User",
        avatar_url: "avatars/00000000-0000-0000-0000-000000000001/photo.webp",
        cities: ["Amsterdam", "Rotterdam"],
        onboarding_prompted_at: null,
        updated_at: new Date("2026-04-10T12:00:00Z"),
      },
    ]);
    fake.on(/FROM event_likes el\s+JOIN posters p/, [
      {
        poster_id: "poster-42",
        search_blob: {
          title: "Jazz Night",
          event_datetime: "2026-05-01T19:00:00+02:00",
          venue_address: "Concertgebouw",
        },
        liked_at: new Date("2026-04-15T10:00:00Z"),
      },
    ]);

    const app = buildApp(memoryStorage, () => sql);
    const res = await app.request("/api/users/me");
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect(body.id).toBe("00000000-0000-0000-0000-000000000001");
    expect(body.email).toBe("local-dev@example.com");
    expect(body.display_name).toBe("Dev User");
    expect(body.avatar_path).toBe(
      "avatars/00000000-0000-0000-0000-000000000001/photo.webp",
    );
    expect(body.avatar_url).toMatch(/^https:\/\/r2\.example\/avatars\//);
    expect(body.cities).toEqual(["Amsterdam", "Rotterdam"]);
    expect(body.likes_count).toBe(1);
    expect(Array.isArray(body.likes)).toBe(true);
    expect((body.likes as Array<{ title: string }>)[0]?.title).toBe("Jazz Night");
  });

  test("handles a user without a profile row", async () => {
    const { sql, fake } = makeFakeSql();
    fake.on(/FROM user_profiles/, []);
    fake.on(/FROM event_likes/, []);

    const app = buildApp(memoryStorage, () => sql);
    const res = await app.request("/api/users/me");
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect(body.display_name).toBeNull();
    expect(body.avatar_url).toBeNull();
    expect(body.cities).toEqual([]);
    expect(body.likes_count).toBe(0);
    expect(body.likes).toEqual([]);
  });
});

describe("PUT /api/users/profile", () => {
  test("UPSERTs the row and echoes the profile shape", async () => {
    const { sql, fake } = makeFakeSql();
    fake.on(/INSERT INTO user_profiles/, (values) => {
      expect(values[1]).toBe("local-dev@example.com");
      return [
        {
          id: "00000000-0000-0000-0000-000000000001",
          email: "local-dev@example.com",
          display_name: "New Name",
          avatar_url: null,
          cities: ["Utrecht"],
          onboarding_prompted_at: null,
          updated_at: new Date(),
        },
      ];
    });
    fake.on(/UPDATE user_profiles\s+SET cities/, []);

    const app = buildApp(memoryStorage, () => sql);
    const res = await app.request("/api/users/profile", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        display_name: "New Name",
        cities: ["Utrecht"],
      }),
    });
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect(body.display_name).toBe("New Name");
    expect(body.cities).toEqual(["Utrecht"]);
    expect(body.avatar_path).toBeNull();
  });

  test("rejects avatar_path that does not match user prefix (403)", async () => {
    const { sql } = makeFakeSql();
    const app = buildApp(memoryStorage, () => sql);
    const res = await app.request("/api/users/profile", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        avatar_path: "avatars/someone-else/pic.webp",
      }),
    });
    expect(res.status).toBe(403);
    const body = (await res.json()) as { detail: string };
    expect(body.detail).toMatch(/does not belong/);
  });

  // Regression (Codex P2): parseOnboardingPromptedAt previously used
  // `new Date(raw)` which normalizes impossible calendar values like
  // `2026-02-30T12:00:00Z` to March 2 and silently stored the shifted
  // timestamp. The parser must reject these with 422 instead.
  test("rejects impossible calendar dates in onboarding_prompted_at (422)", async () => {
    const { sql } = makeFakeSql();
    const app = buildApp(memoryStorage, () => sql);
    const res = await app.request("/api/users/profile", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        onboarding_prompted_at: "2026-02-30T12:00:00Z",
      }),
    });
    expect(res.status).toBe(422);
    const body = (await res.json()) as { detail: string };
    expect(body.detail).toMatch(/valid datetime/);
  });

  test("rejects onboarding_prompted_at without timezone info (422)", async () => {
    const { sql } = makeFakeSql();
    const app = buildApp(memoryStorage, () => sql);
    const res = await app.request("/api/users/profile", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        onboarding_prompted_at: "2026-04-16T12:00:00",
      }),
    });
    expect(res.status).toBe(422);
    const body = (await res.json()) as { detail: string };
    expect(body.detail).toMatch(/timezone/);
  });

  // Regression (Codex follow-up): time-field overflow must be rejected.
  // `2026-02-28T24:00:00Z` normalizes to March 1, `...T12:60:00Z` to
  // the next hour. Our prior strict fix only round-tripped year/month/
  // day, letting these through. Now every H/M/S is bounded.
  test("rejects onboarding_prompted_at time overflow (24:00, :60)", async () => {
    const { sql } = makeFakeSql();
    const app = buildApp(memoryStorage, () => sql);
    for (const badTs of [
      "2026-02-28T24:00:00Z",
      "2026-05-01T12:60:00Z",
      "2026-05-01T12:00:60Z",
    ]) {
      const res = await app.request("/api/users/profile", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ onboarding_prompted_at: badTs }),
      });
      expect(res.status).toBe(422);
    }
  });
});

describe("POST /api/users/onboarding/prompted", () => {
  test("flips the flag and returns an ISO timestamp", async () => {
    const { sql, fake } = makeFakeSql();
    fake.on(/INSERT INTO user_profiles/, [
      {
        id: "00000000-0000-0000-0000-000000000001",
        email: "local-dev@example.com",
        display_name: null,
        avatar_url: null,
        cities: null,
        onboarding_prompted_at: new Date("2026-04-16T12:00:00Z"),
        updated_at: new Date(),
      },
    ]);

    const app = buildApp(memoryStorage, () => sql);
    const res = await app.request("/api/users/onboarding/prompted", {
      method: "POST",
    });
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect(body.onboarding_prompted_at).toBe("2026-04-16T12:00:00.000Z");
  });
});

describe("POST /api/users/avatar", () => {
  test("rejects 21 MB payload with 413 body", async () => {
    const { sql } = makeFakeSql();
    const app = buildApp(memoryStorage, () => sql);

    const huge = new Uint8Array(21 * 1024 * 1024);
    const form = new FormData();
    form.append("file", new Blob([huge], { type: "image/png" }), "big.png");

    const res = await app.request("/api/users/avatar", {
      method: "POST",
      body: form,
    });
    expect(res.status).toBe(413);
    const body = (await res.json()) as { detail: string };
    expect(body.detail).toMatch(/too large/i);
  });

  test("returns 415 for non-image payload", async () => {
    const { sql } = makeFakeSql();
    const app = buildApp(memoryStorage, () => sql);

    const text = new Uint8Array(2000).fill(65);
    const form = new FormData();
    form.append("file", new Blob([text], { type: "image/png" }), "pretend.png");

    const res = await app.request("/api/users/avatar", {
      method: "POST",
      body: form,
    });
    expect(res.status).toBe(415);
    const body = (await res.json()) as { detail: string };
    expect(body.detail).toMatch(/not a valid image/i);
  });
});
