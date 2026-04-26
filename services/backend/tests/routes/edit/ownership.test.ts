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
    if (
      text.includes(
        "FROM posters p\n      WHERE LOWER(TRIM(p.uploaded_by)) = LOWER(TRIM($1))",
      )
    ) {
      const email = String(flat[0]).trim().toLowerCase();
      // Honor the LIMIT bound in $3 so tests exercise the real production
      // cap (publish-dashboard regression).
      const limit = Number(flat[2]);
      const rows = Array.from(posters.values())
        .filter(
          (p) => (p.uploaded_by ?? "").trim().toLowerCase() === email,
        )
        .map((p) => ({ ...p, file_path: null, published: true, created_at: null, search_blob: null }));
      return rows.slice(0, limit);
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
    expect(body.detail).toContain("No Authorization header");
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

  // Regression: the publish dashboard derives the "Published" tab count
  // from `array.length`, so a silent SQL `LIMIT` on this list endpoint
  // under-counts users with > limit published posters. The fake SQL above
  // honors `$3`, so this fails at the legacy `LIMIT 50` and passes once
  // `USER_POSTERS_LIMIT` is lifted.
  test("returns all 60 posters when the user owns more than the legacy 50-row cap", async () => {
    const SEED_COUNT = 60;
    for (let i = 0; i < SEED_COUNT; i += 1) {
      const id = `bulk-${String(i).padStart(4, "0")}`;
      fakeSql._posters.set(id, {
        poster_id: id,
        uploaded_by: "owner@example.com",
        status: "compiled",
      });
    }
    const res = await buildApp().request("/api/my-posters");
    expect(res.status).toBe(200);
    const body = (await res.json()) as { poster_id: string }[];
    expect(body).toHaveLength(SEED_COUNT);
  });
});

// Regression (WP-03): every ownership surface must lowercase both sides
// of the email compare. Prior bugs: `/status` raw-compared,
// `fetchUserPosters` raw-compared, `requirePosterOwner` lowercased. The
// result was that a mixed-case owner could PATCH but couldn't read the
// `/status` of the same poster or see it in `/my-posters`.
describe("WP-03 mixed-case email ownership", () => {
  test("`/can-edit` returns true when stored casing differs from caller", async () => {
    fakeSql._posters.set("p-mix-1", {
      poster_id: "p-mix-1",
      uploaded_by: "Alice@Example.com",
      status: "compiled",
    });
    setEnv({ AUTH_BYPASS_USER_EMAIL: "alice@example.com" });
    const res = await buildApp().request("/api/poster/p-mix-1/can-edit");
    expect(res.status).toBe(200);
    const body = (await res.json()) as { can_edit: boolean };
    expect(body.can_edit).toBe(true);
  });

  test("`/status` 200 (not 403) when stored casing differs", async () => {
    fakeSql._posters.set(
      "11111111-1111-4111-8111-111111111111",
      {
        poster_id: "11111111-1111-4111-8111-111111111111",
        uploaded_by: "Alice@Example.com",
        status: "enriched",
      },
    );
    setEnv({ AUTH_BYPASS_USER_EMAIL: "alice@example.com" });
    const res = await buildApp().request(
      "/api/poster/11111111-1111-4111-8111-111111111111/status",
    );
    expect(res.status).toBe(200);
    const body = (await res.json()) as { poster_id: string; status: string };
    expect(body.poster_id).toBe("11111111-1111-4111-8111-111111111111");
    expect(body.status).toBe("enriched");
  });

  test("`/my-posters` includes rows where only case differs", async () => {
    fakeSql._posters.set("p-mix-3", {
      poster_id: "p-mix-3",
      uploaded_by: "Alice@Example.com",
      status: "compiled",
    });
    fakeSql._posters.set("p-mix-4", {
      poster_id: "p-mix-4",
      uploaded_by: "bob@example.com",
      status: "compiled",
    });
    setEnv({ AUTH_BYPASS_USER_EMAIL: "alice@example.com" });
    const res = await buildApp().request("/api/my-posters");
    expect(res.status).toBe(200);
    const body = (await res.json()) as { poster_id: string }[];
    expect(body.map((p) => p.poster_id)).toEqual(["p-mix-3"]);
  });
});
