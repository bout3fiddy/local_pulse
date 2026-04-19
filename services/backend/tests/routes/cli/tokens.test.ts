/**
 * `/api/cli/tokens` admin — JWT-authenticated lifecycle tests.
 *
 * The LOCAL_MODE + AUTH_BYPASS test env pretends the caller is already
 * signed in; we swap out the DB queries with a captured in-memory store
 * so create → list → revoke round-trips without Postgres.
 */

import {
  afterAll,
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  mock,
  test,
} from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";
import { resetBypassWarningForTesting } from "../../../src/auth/bypass";
import { gzipMiddleware } from "../../../src/middleware/gzip";

// ---------------------------------------------------------------------------
// In-memory token store wired behind the service layer.
// ---------------------------------------------------------------------------

interface StoredToken {
  id: string;
  userId: string;
  name: string;
  token_prefix: string;
  scopes: string[];
  expires_at: Date | null;
  created_at: Date | null;
  last_used_at: Date | null;
  revoked_at: Date | null;
  token_hash: string;
}

const store = new Map<string, StoredToken>();
const KNOWN_USER_ID = "00000000-0000-0000-0000-000000000001";

mock.module("../../../src/db/queries/cli-tokens", () => ({
  async listActiveCliTokens(_sql: unknown, userId: string) {
    return Array.from(store.values())
      .filter(
        (t) =>
          t.userId === userId &&
          t.revoked_at === null &&
          (t.expires_at === null || t.expires_at.getTime() > Date.now()),
      )
      .sort((a, b) => (b.created_at?.getTime() ?? 0) - (a.created_at?.getTime() ?? 0))
      .slice(0, 10)
      .map((t) => ({
        id: t.id,
        name: t.name,
        scopes: t.scopes,
        token_prefix: t.token_prefix,
        expires_at: t.expires_at,
        created_at: t.created_at,
        last_used_at: t.last_used_at,
      }));
  },
  async countActiveCliTokens(_sql: unknown, userId: string) {
    return Array.from(store.values()).filter(
      (t) =>
        t.userId === userId &&
        t.revoked_at === null &&
        (t.expires_at === null || t.expires_at.getTime() > Date.now()),
    ).length;
  },
  async insertCliToken(
    _sql: unknown,
    args: {
      tokenId: string;
      userId: string;
      name: string;
      tokenHash: string;
      tokenPrefix: string;
      scopes: readonly string[];
      expiresAt: Date;
    },
  ) {
    const row: StoredToken = {
      id: args.tokenId,
      userId: args.userId,
      name: args.name,
      token_prefix: args.tokenPrefix,
      scopes: [...args.scopes],
      expires_at: args.expiresAt,
      created_at: new Date(),
      last_used_at: null,
      revoked_at: null,
      token_hash: args.tokenHash,
    };
    store.set(args.tokenId, row);
    return {
      id: row.id,
      name: row.name,
      scopes: row.scopes,
      token_prefix: row.token_prefix,
      expires_at: row.expires_at,
      created_at: row.created_at,
    };
  },
  async revokeCliToken(_sql: unknown, tokenId: string, userId: string) {
    const row = store.get(tokenId);
    if (!row || row.userId !== userId || row.revoked_at !== null) return null;
    row.revoked_at = new Date();
    return row.id;
  },
  async resolveUserProfileId(_sql: unknown, userId: string) {
    return userId === KNOWN_USER_ID ? userId : null;
  },
}));

mock.module("../../../src/db/pool", () => ({
  getPool: () => ({}),
  closePool: async () => {},
  resetPoolForTesting: () => {},
}));

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.SITE_URL = "http://localhost:8000";
  process.env.APP_NAME = "Local Pulse";
  process.env.AUTH_BYPASS = "true";
  process.env.AUTH_BYPASS_IN_TESTS = "true";
  process.env.AUTH_BYPASS_USER_EMAIL = "local-dev@example.com";
  process.env.AUTH_BYPASS_USER_ID = KNOWN_USER_ID;
  process.env.LP_CLI_MAX_ACTIVE_TOKENS_PER_USER = "2";
  resetSettingsForTesting();
  resetBypassWarningForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

beforeEach(() => {
  store.clear();
});

afterEach(() => {
  store.clear();
});

async function buildApp() {
  const { registerCliTokenRoutes } = await import(
    "../../../src/routes/cli/tokens"
  );
  const app = new Hono<AppEnv>();
  app.use("*", gzipMiddleware());
  registerCliTokenRoutes(app);
  return app;
}

describe("/api/cli/tokens", () => {
  test("round-trips create → list → revoke", async () => {
    const app = await buildApp();

    // 1. List is empty initially.
    const listEmpty = await app.request("/api/cli/tokens");
    expect(listEmpty.status).toBe(200);
    expect(await listEmpty.json()).toEqual({ tokens: [] });

    // 2. Create.
    const createRes = await app.request("/api/cli/tokens", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ name: "Laptop" }),
    });
    expect(createRes.status).toBe(200);
    const created = (await createRes.json()) as {
      token: string;
      token_id: string;
      name: string;
      scopes: string[];
      token_prefix: string;
    };
    expect(created.name).toBe("Laptop");
    expect(created.scopes.length).toBeGreaterThan(0);
    expect(created.token.startsWith("lp_cli_")).toBe(true);
    expect(created.token_prefix.startsWith("lp_cli_")).toBe(true);
    expect(created.token).toContain(created.token_id);

    // 3. List shows the new token.
    const listRes = await app.request("/api/cli/tokens");
    const listed = (await listRes.json()) as { tokens: Array<{ id: string; name: string }> };
    expect(listed.tokens).toHaveLength(1);
    expect(listed.tokens[0]!.id).toBe(created.token_id);

    // 4. Revoke.
    const revokeRes = await app.request(
      `/api/cli/tokens/${created.token_id}`,
      { method: "DELETE" },
    );
    expect(revokeRes.status).toBe(200);
    expect(await revokeRes.json()).toEqual({
      revoked: true,
      token_id: created.token_id,
    });

    // 5. Second revoke → 404.
    const revokeAgain = await app.request(
      `/api/cli/tokens/${created.token_id}`,
      { method: "DELETE" },
    );
    expect(revokeAgain.status).toBe(404);

    // 6. List is empty again.
    const listFinal = await app.request("/api/cli/tokens");
    expect(await listFinal.json()).toEqual({ tokens: [] });
  });

  test("enforces per-user quota", async () => {
    const app = await buildApp();
    for (let i = 0; i < 2; i += 1) {
      const res = await app.request("/api/cli/tokens", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ name: `Token ${i}` }),
      });
      expect(res.status).toBe(200);
    }
    const overLimit = await app.request("/api/cli/tokens", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ name: "Token 3" }),
    });
    expect(overLimit.status).toBe(409);
  });

  test("revoke of unknown token returns 404", async () => {
    const app = await buildApp();
    const res = await app.request(
      "/api/cli/tokens/00000000-0000-0000-0000-000000000042",
      { method: "DELETE" },
    );
    expect(res.status).toBe(404);
  });
});
