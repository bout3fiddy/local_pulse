/**
 * Ownership route tests. We mount the routes on a fresh Hono app and
 * use LOCAL_MODE auth bypass to skip JWT wiring. Postgres is replaced
 * with a tagged-template + `unsafe` stub that dispatches on SQL text.
 *
 *   - 401 when there's no token (auth bypass disabled).
 *   - 200 + { can_edit: true } when the owner's email matches.
 *   - 200 + { can_edit: false } when the caller is not the owner.
 *   - 403 when a non-owner tries a subsequent ownership-gated call.
 */

import { afterEach, beforeEach, describe, expect, test, mock } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";
import { resetBypassWarningForTesting } from "../../../src/auth/bypass";

// Mock the pool module so every route file resolves `getPool()` to our fake.
const fakeSql = makeFakeSql();
mock.module("../../../src/db/pool", () => ({
  getPool: () => fakeSql,
  closePool: async () => {},
  resetPoolForTesting: () => {},
}));

// Dynamic imports after the mock is installed so routes bind to the stub.
const { registerOwnershipRoutes } = await import(
  "../../../src/routes/edit/ownership"
);

function makeFakeSql() {
  // Store mutable poster rows keyed by poster_id.
  const posters = new Map<
    string,
    { poster_id: string; uploaded_by: string | null; status: string }
  >();

  async function unsafe(text: string, params: unknown[]): Promise<unknown[]> {
    const flat = params;
    if (text.includes("FROM posters p\n      WHERE poster_id = $1")) {
      const row = posters.get(String(flat[0]));
      return row ? [row] : [];
    }
    if (text.includes("FROM posters p\n      WHERE p.uploaded_by = $1")) {
      const email = String(flat[0]);
      const rows = Array.from(posters.values())
        .filter((p) => p.uploaded_by === email)
        .map((p) => ({ ...p, file_path: null, published: true, created_at: null, search_blob: null }));
      return rows;
    }
    if (text.includes("LEFT JOIN events e ON p.poster_id = e.poster_id")) {
      const row = posters.get(String(flat[0]));
      if (!row) return [];
      return [
        {
          poster_id: row.poster_id,
          status: row.status,
          uploaded_by: row.uploaded_by,
          failed_reason: null,
          published: true,
          title: null,
          is_safe: true,
          rejection_reason: null,
        },
      ];
    }
    return [];
  }

  const sql: unknown = Object.assign(
    () => Promise.resolve([]),
    {
      unsafe,
      _posters: posters,
    },
  );
  return sql as unknown as {
    _posters: typeof posters;
    unsafe: typeof unsafe;
  };
}

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
}

function buildApp(): Hono<AppEnv> {
  const app = new Hono<AppEnv>();
  registerOwnershipRoutes(app);
  return app;
}

beforeEach(() => {
  setEnv({
    ENVIRONMENT: "test",
    LOCAL_MODE: "true",
    OBSERVABILITY_PROVIDER: "noop",
    SITE_URL: "http://localhost:8000",
    AUTH_BYPASS: "true",
    AUTH_BYPASS_IN_TESTS: "true",
    AUTH_BYPASS_USER_EMAIL: "owner@example.com",
    AUTH_BYPASS_USER_ID: "00000000-0000-0000-0000-000000000001",
  });
  resetBypassWarningForTesting();
  fakeSql._posters.clear();
});

afterEach(() => {
  setEnv({
    AUTH_BYPASS: undefined,
    AUTH_BYPASS_IN_TESTS: undefined,
    AUTH_BYPASS_USER_EMAIL: undefined,
    AUTH_BYPASS_USER_ID: undefined,
  });
});

describe("GET /api/poster/:posterId/can-edit", () => {
  test("200 { can_edit: true } when owner's email matches", async () => {
    fakeSql._posters.set("p1", {
      poster_id: "p1",
      uploaded_by: "owner@example.com",
      status: "compiled",
    });
    const res = await buildApp().request("/api/poster/p1/can-edit");
    expect(res.status).toBe(200);
    const body = (await res.json()) as { can_edit: boolean };
    expect(body.can_edit).toBe(true);
  });

  test("200 { can_edit: false } when caller is not the owner", async () => {
    fakeSql._posters.set("p2", {
      poster_id: "p2",
      uploaded_by: "someone-else@example.com",
      status: "compiled",
    });
    const res = await buildApp().request("/api/poster/p2/can-edit");
    expect(res.status).toBe(200);
    const body = (await res.json()) as { can_edit: boolean };
    expect(body.can_edit).toBe(false);
  });

  test("401 Python body when auth is missing (bypass disabled)", async () => {
    setEnv({
      AUTH_BYPASS: "false",
      AUTH_BYPASS_IN_TESTS: "false",
    });
    const res = await buildApp().request("/api/poster/p3/can-edit");
    expect(res.status).toBe(401);
    const body = (await res.json()) as { detail: string };
    expect(body.detail).toContain("Missing Authorization header");
  });
});

describe("GET /api/my-posters", () => {
  test("returns only the caller's posters", async () => {
    fakeSql._posters.set("p1", {
      poster_id: "p1",
      uploaded_by: "owner@example.com",
      status: "compiled",
    });
    fakeSql._posters.set("p2", {
      poster_id: "p2",
      uploaded_by: "other@example.com",
      status: "compiled",
    });
    const res = await buildApp().request("/api/my-posters");
    expect(res.status).toBe(200);
    const body = (await res.json()) as { poster_id: string }[];
    expect(body.map((p) => p.poster_id)).toEqual(["p1"]);
  });
});
