/**
 * `DELETE /api/poster/{id}` regression tests for WP-03.
 *
 * Two guarantees:
 *
 *  1. The status gate accepts the same tuple as PATCH
 *     (`["enriched", "compiled"]`). Before WP-03, delete only allowed
 *     `"compiled"` so an owner who edited an `enriched` row got a 409
 *     "not published yet" on delete.
 *
 *  2. Ownership is case-insensitive. A poster stored with
 *     `uploaded_by = "Alice@Example.com"` must be deletable by the same
 *     user signed in as `alice@example.com`.
 *
 * Postgres is faked via a tagged-template-shaped stub that dispatches
 * on SQL text; storage is a no-op `PosterStorage`.
 */

import { afterEach, beforeEach, describe, expect, test, mock } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";
import { resetBypassWarningForTesting } from "../../../src/auth/bypass";

// Poster row store, keyed by poster_id. The stub mirrors the exact SQL
// text emitted by `db/queries/edit.ts` helpers; see comments inline.
const fakeSql = makeFakeSql();
mock.module("../../../src/db/pool", () => ({
  getPool: () => fakeSql,
  closePool: async () => {},
  resetPoolForTesting: () => {},
}));

const { registerDeleteRoute } = await import(
  "../../../src/routes/edit/delete"
);

function makeFakeSql() {
  interface PosterRow {
    poster_id: string;
    uploaded_by: string | null;
    status: string;
    published: boolean;
    file_path: string | null;
    search_blob: unknown;
  }
  const posters = new Map<string, PosterRow>();

  async function unsafe(text: string, params: unknown[]): Promise<unknown[]> {
    // `fetchPosterMetadata` — single-row lookup
    if (
      text.includes("FROM posters p") &&
      text.includes("WHERE poster_id = $1") &&
      text.includes("LIMIT $2")
    ) {
      const row = posters.get(String(params[0]));
      return row ? [row] : [];
    }

    // `fetchPosterMediaPaths`
    if (
      text.includes("SELECT storage_path, preview_path") &&
      text.includes("FROM poster_media")
    ) {
      return [];
    }

    // `deletePosterAndChildren` — cascade + terminal DELETE from posters
    if (text.includes("DELETE FROM posters") && text.includes("RETURNING")) {
      const id = String(params[0]);
      const existed = posters.delete(id);
      return existed ? [{ poster_id: id }] : [];
    }
    if (text.includes("DELETE FROM event_likes")) return [];
    if (text.includes("DELETE FROM poster_media")) return [];
    if (text.includes("DELETE FROM events")) return [];

    return [];
  }

  // `sql.begin` runs the callback with the same `unsafe` stub so that
  // the transactional deletes in `deletePosterAndChildren` see the same
  // in-memory store.
  interface TxStub {
    unsafe: (text: string, params: unknown[]) => Promise<unknown[]>;
  }
  const tx: TxStub = { unsafe };
  async function begin<T>(cb: (tx: TxStub) => Promise<T>): Promise<T> {
    return cb(tx);
  }

  return {
    unsafe,
    begin,
    _posters: posters,
  };
}

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
}

function noopStorage() {
  return {
    async uploadObject() {
      return { objectPath: "", contentType: "application/octet-stream" };
    },
    async deleteObject() {
      return true;
    },
  };
}

function buildApp(): Hono<AppEnv> {
  const app = new Hono<AppEnv>();
  registerDeleteRoute(app, { storage: noopStorage() });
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
    AUTH_BYPASS_USER_EMAIL: "alice@example.com",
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

describe("DELETE /api/poster/:posterId — WP-03 status gate", () => {
  test("accepts `enriched` status (regression: prior code returned 409)", async () => {
    fakeSql._posters.set("p-enr-1", {
      poster_id: "p-enr-1",
      uploaded_by: "alice@example.com",
      status: "enriched",
      published: true,
      file_path: null,
      search_blob: null,
    });
    const res = await buildApp().request("/api/poster/p-enr-1", {
      method: "DELETE",
    });
    expect(res.status).toBe(200);
    const body = (await res.json()) as { status: string; poster_id: string };
    expect(body.status).toBe("success");
    expect(body.poster_id).toBe("p-enr-1");
    expect(fakeSql._posters.has("p-enr-1")).toBe(false);
  });

  test("accepts `compiled` status", async () => {
    fakeSql._posters.set("p-cmp-1", {
      poster_id: "p-cmp-1",
      uploaded_by: "alice@example.com",
      status: "compiled",
      published: true,
      file_path: null,
      search_blob: null,
    });
    const res = await buildApp().request("/api/poster/p-cmp-1", {
      method: "DELETE",
    });
    expect(res.status).toBe(200);
  });

  test("rejects non-publishable statuses with 409", async () => {
    fakeSql._posters.set("p-pending", {
      poster_id: "p-pending",
      uploaded_by: "alice@example.com",
      status: "pending_enrichment",
      published: false,
      file_path: null,
      search_blob: null,
    });
    const res = await buildApp().request("/api/poster/p-pending", {
      method: "DELETE",
    });
    expect(res.status).toBe(409);
  });
});

describe("DELETE /api/poster/:posterId — WP-03 case-insensitive ownership", () => {
  test("deletes when stored uploaded_by differs only in casing", async () => {
    fakeSql._posters.set("p-case", {
      poster_id: "p-case",
      uploaded_by: "Alice@Example.com", // mixed case stored
      status: "compiled",
      published: true,
      file_path: null,
      search_blob: null,
    });
    setEnv({ AUTH_BYPASS_USER_EMAIL: "alice@example.com" });
    const res = await buildApp().request("/api/poster/p-case", {
      method: "DELETE",
    });
    expect(res.status).toBe(200);
    expect(fakeSql._posters.has("p-case")).toBe(false);
  });

  test("403 when a different user tries to delete", async () => {
    fakeSql._posters.set("p-owned-by-bob", {
      poster_id: "p-owned-by-bob",
      uploaded_by: "bob@example.com",
      status: "compiled",
      published: true,
      file_path: null,
      search_blob: null,
    });
    setEnv({ AUTH_BYPASS_USER_EMAIL: "alice@example.com" });
    const res = await buildApp().request("/api/poster/p-owned-by-bob", {
      method: "DELETE",
    });
    expect(res.status).toBe(403);
    expect(fakeSql._posters.has("p-owned-by-bob")).toBe(true);
  });
});
