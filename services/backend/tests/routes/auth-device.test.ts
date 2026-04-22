/**
 * `/api/auth/device/*` — RFC 8628 device authorization grant tests.
 *
 * Mocks the device-codes + cli-tokens DB query modules with in-memory
 * stores so the full state machine round-trips without Postgres. Hanko
 * auth is satisfied via the existing AUTH_BYPASS test path.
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

import {
  DEVICE_CODE,
  DEVICE_CODE_PATHS,
  DEVICE_TOKEN_ERROR,
} from "@localpulse/api-contracts";

import type { AppEnv } from "../../src/app/createApp";
import { resetSettingsForTesting } from "../../src/config/env";
import { resetBypassWarningForTesting } from "../../src/auth/bypass";
import { gzipMiddleware } from "../../src/middleware/gzip";

// ---------------------------------------------------------------------------
// In-memory device_codes store
// ---------------------------------------------------------------------------

interface StoredDeviceCode {
  device_code: string;
  user_code: string;
  status: "pending" | "approved" | "consumed" | "denied" | "expired";
  bound_user_id: string | null;
  bound_token_id: string | null;
  client_user_agent: string | null;
  created_at: Date;
  expires_at: Date;
  approved_at: Date | null;
  consumed_at: Date | null;
  last_polled_at: Date | null;
}

const deviceStore = new Map<string, StoredDeviceCode>();
const KNOWN_USER_ID = "00000000-0000-0000-0000-000000000001";

mock.module("../../src/db/queries/device-codes", () => ({
  async insertDeviceCode(_sql: unknown, args: any) {
    const conflict = Array.from(deviceStore.values()).find(
      (r) => r.user_code === args.userCode && r.status === "pending",
    );
    if (conflict) {
      const err: Error & { code?: string } = new Error("unique violation");
      err.code = "23505";
      throw err;
    }
    const row: StoredDeviceCode = {
      device_code: args.deviceCode,
      user_code: args.userCode,
      status: "pending",
      bound_user_id: null,
      bound_token_id: null,
      client_user_agent: args.clientUserAgent ?? null,
      created_at: new Date(),
      expires_at: args.expiresAt,
      approved_at: null,
      consumed_at: null,
      last_polled_at: null,
    };
    deviceStore.set(args.deviceCode, row);
    return { ...row };
  },
  async findDeviceCodeByDeviceCode(_sql: unknown, deviceCode: string) {
    const row = deviceStore.get(deviceCode);
    return row ? { ...row } : null;
  },
  async findPendingByUserCode(_sql: unknown, userCode: string) {
    const row = Array.from(deviceStore.values()).find(
      (r) => r.user_code === userCode && r.status === "pending",
    );
    return row ? { ...row } : null;
  },
  async expireDeviceCode(_sql: unknown, deviceCode: string) {
    const row = deviceStore.get(deviceCode);
    if (row && (row.status === "pending" || row.status === "approved")) {
      row.status = "expired";
    }
  },
  async touchPolledAt(_sql: unknown, deviceCode: string) {
    const row = deviceStore.get(deviceCode);
    if (!row || row.status !== "pending") return null;
    const previous = row.last_polled_at;
    row.last_polled_at = new Date();
    return previous;
  },
  async approvePendingDeviceCode(_sql: unknown, args: any) {
    const row = Array.from(deviceStore.values()).find(
      (r) =>
        r.user_code === args.userCode &&
        r.status === "pending" &&
        r.expires_at.getTime() > Date.now(),
    );
    if (!row) return null;
    row.status = "approved";
    row.bound_user_id = args.userId;
    row.approved_at = new Date();
    return { ...row };
  },
  async claimApprovedDeviceCode(_sql: unknown, deviceCode: string) {
    const row = deviceStore.get(deviceCode);
    if (
      !row ||
      row.status !== "approved" ||
      row.expires_at.getTime() <= Date.now()
    ) {
      return null;
    }
    row.status = "consumed";
    row.consumed_at = new Date();
    return { ...row };
  },
  async attachDeviceCodeBoundToken(
    _sql: unknown,
    deviceCode: string,
    boundTokenId: string,
  ) {
    if (attachThrowsOnce) {
      attachThrowsOnce = false;
      throw new Error("simulated transient DB failure on attach");
    }
    const row = deviceStore.get(deviceCode);
    if (!row) return;
    row.bound_token_id = boundTokenId;
  },
  async revertClaimedDeviceCode(_sql: unknown, deviceCode: string) {
    const row = deviceStore.get(deviceCode);
    if (
      !row ||
      row.status !== "consumed" ||
      row.bound_token_id !== null
    ) {
      return false;
    }
    row.status = "approved";
    row.consumed_at = null;
    return true;
  },
}));

/** Regression knob — when true, the next `attachDeviceCodeBoundToken`
 * call throws and the flag is cleared so the rest of the suite behaves
 * normally. */
let attachThrowsOnce = false;

// Inject a fake minter via the route's `createCliToken` option so this
// test doesn't pollute the global `mock.module` namespace shared with
// `tests/routes/cli/tokens.test.ts`.
let mintCount = 0;
async function fakeCreateCliToken(
  _sql: unknown,
  userId: string,
  args: { name: string },
) {
  mintCount += 1;
  return {
    token: `lp_cli_${userId.slice(0, 8)}_secret-${mintCount}`,
    token_id: `tok-${mintCount}`,
    name: args.name,
    scopes: ["settings.cli.write"],
    token_prefix: `lp_cli_${userId.slice(0, 8)}`,
    expires_at: new Date(Date.now() + 86_400_000).toISOString(),
    created_at: new Date().toISOString(),
  };
}

mock.module("../../src/db/pool", () => ({
  getPool: () => ({}),
  closePool: async () => {},
  resetPoolForTesting: () => {},
}));

// ---------------------------------------------------------------------------
// Test bootstrap
// ---------------------------------------------------------------------------

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.SITE_URL = "https://localpulse.nl";
  process.env.APP_NAME = "Local Pulse";
  process.env.AUTH_BYPASS = "true";
  process.env.AUTH_BYPASS_IN_TESTS = "true";
  process.env.AUTH_BYPASS_USER_EMAIL = "human@example.com";
  process.env.AUTH_BYPASS_USER_ID = KNOWN_USER_ID;
  resetSettingsForTesting();
  resetBypassWarningForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

beforeEach(() => {
  deviceStore.clear();
  mintCount = 0;
  attachThrowsOnce = false;
});

afterEach(() => {
  deviceStore.clear();
});

async function buildApp() {
  const { registerDeviceAuthRoutes } = await import(
    "../../src/routes/auth-device"
  );
  const app = new Hono<AppEnv>();
  app.use("*", gzipMiddleware());
  registerDeviceAuthRoutes(app, { createCliToken: fakeCreateCliToken });
  return app;
}

async function postJson(app: Hono<AppEnv>, path: string, body: unknown) {
  return app.request(path, {
    method: "POST",
    headers: { "content-type": "application/json", "user-agent": "bun-test/1.0" },
    body: JSON.stringify(body),
  });
}

async function issueCode(app: Hono<AppEnv>) {
  const res = await app.request(DEVICE_CODE_PATHS.CODE, {
    method: "POST",
    headers: { "user-agent": "bun-test/1.0" },
  });
  expect(res.status).toBe(200);
  return (await res.json()) as {
    device_code: string;
    user_code: string;
    verification_uri: string;
    verification_uri_complete: string;
    expires_in: number;
    interval: number;
  };
}

// ---------------------------------------------------------------------------
// /code
// ---------------------------------------------------------------------------

describe(`POST ${DEVICE_CODE_PATHS.CODE}`, () => {
  test("returns a well-formed RFC 8628 response with verification URLs rooted at siteUrl", async () => {
    const app = await buildApp();
    const issued = await issueCode(app);
    expect(issued.device_code.length).toBeGreaterThan(40);
    expect(issued.user_code.length).toBe(DEVICE_CODE.USER_CODE_LENGTH);
    expect(issued.verification_uri).toBe("https://localpulse.nl/dev");
    expect(issued.verification_uri_complete).toContain(
      `user_code=${issued.user_code}`,
    );
    expect(issued.expires_in).toBe(DEVICE_CODE.EXPIRES_IN_SECONDS);
    expect(issued.interval).toBe(DEVICE_CODE.POLL_INTERVAL_SECONDS);
  });

  test("persists a pending row keyed by device_code", async () => {
    const app = await buildApp();
    const issued = await issueCode(app);
    const stored = deviceStore.get(issued.device_code)!;
    expect(stored.status).toBe("pending");
    expect(stored.user_code).toBe(issued.user_code);
    expect(stored.client_user_agent).toBe("bun-test/1.0");
  });
});

// ---------------------------------------------------------------------------
// /token
// ---------------------------------------------------------------------------

describe(`POST ${DEVICE_CODE_PATHS.TOKEN}`, () => {
  test("returns expired_token for an unknown device_code", async () => {
    const app = await buildApp();
    const res = await postJson(app, DEVICE_CODE_PATHS.TOKEN, {
      grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
      device_code: "does-not-exist",
    });
    expect(res.status).toBe(400);
    const body = (await res.json()) as { code: string; detail: string };
    expect(body.code).toBe(DEVICE_TOKEN_ERROR.EXPIRED_TOKEN);
    expect(typeof body.detail).toBe("string");
  });

  test("returns authorization_pending while waiting for approval", async () => {
    const app = await buildApp();
    const issued = await issueCode(app);
    const res = await postJson(app, DEVICE_CODE_PATHS.TOKEN, {
      grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
      device_code: issued.device_code,
    });
    expect(res.status).toBe(400);
    const body = (await res.json()) as { code: string; detail: string };
    expect(body.code).toBe(DEVICE_TOKEN_ERROR.AUTHORIZATION_PENDING);
    expect(typeof body.detail).toBe("string");
  });

  test("returns slow_down on a sub-interval second poll", async () => {
    const app = await buildApp();
    const issued = await issueCode(app);
    const first = await postJson(app, DEVICE_CODE_PATHS.TOKEN, {
      grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
      device_code: issued.device_code,
    });
    const firstBody = (await first.json()) as { code: string };
    expect(firstBody.code).toBe(DEVICE_TOKEN_ERROR.AUTHORIZATION_PENDING);
    const second = await postJson(app, DEVICE_CODE_PATHS.TOKEN, {
      grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
      device_code: issued.device_code,
    });
    const secondBody = (await second.json()) as { code: string; detail: string };
    expect(secondBody.code).toBe(DEVICE_TOKEN_ERROR.SLOW_DOWN);
    expect(typeof secondBody.detail).toBe("string");
  });

  test("returns expired_token after the TTL has passed", async () => {
    const app = await buildApp();
    const issued = await issueCode(app);
    deviceStore.get(issued.device_code)!.expires_at = new Date(Date.now() - 1_000);
    const res = await postJson(app, DEVICE_CODE_PATHS.TOKEN, {
      grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
      device_code: issued.device_code,
    });
    const body = (await res.json()) as { code: string; detail: string };
    expect(body.code).toBe(DEVICE_TOKEN_ERROR.EXPIRED_TOKEN);
    expect(typeof body.detail).toBe("string");
    expect(deviceStore.get(issued.device_code)!.status).toBe("expired");
  });

  test("rejects the wrong grant_type literal", async () => {
    const app = await buildApp();
    const res = await postJson(app, DEVICE_CODE_PATHS.TOKEN, {
      grant_type: "client_credentials",
      device_code: "anything",
    });
    expect(res.status).toBe(422);
  });

  test("once approved → mints lp_cli_* token, marks consumed, second poll returns expired_token", async () => {
    const app = await buildApp();
    const issued = await issueCode(app);

    // Browser-side approval (Hanko-bypass session).
    const approveRes = await postJson(app, DEVICE_CODE_PATHS.APPROVE, {
      user_code: issued.user_code,
    });
    expect(approveRes.status).toBe(200);
    expect(deviceStore.get(issued.device_code)!.status).toBe("approved");

    // CLI poll picks up the token.
    const claim = await postJson(app, DEVICE_CODE_PATHS.TOKEN, {
      grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
      device_code: issued.device_code,
    });
    expect(claim.status).toBe(200);
    const body = (await claim.json()) as {
      access_token: string;
      token_type: string;
      scope: string;
    };
    expect(body.access_token.startsWith("lp_cli_")).toBe(true);
    expect(body.token_type).toBe("bearer");
    expect(body.scope.length).toBeGreaterThan(0);

    const stored = deviceStore.get(issued.device_code)!;
    expect(stored.status).toBe("consumed");
    expect(stored.bound_user_id).toBe(KNOWN_USER_ID);
    expect(stored.bound_token_id).toBe("tok-1");

    // Replay the claim — one-shot.
    const replay = await postJson(app, DEVICE_CODE_PATHS.TOKEN, {
      grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
      device_code: issued.device_code,
    });
    expect(replay.status).toBe(400);
    const replayBody = (await replay.json()) as { code: string; detail: string };
    expect(replayBody.code).toBe(DEVICE_TOKEN_ERROR.EXPIRED_TOKEN);
    expect(typeof replayBody.detail).toBe("string");
  });

  test("successful mint still returns the token when the bound_token_id backfill fails", async () => {
    // Regression: `attachDeviceCodeBoundToken` is best-effort — the FK
    // link is nice-to-have for audit but the CLI must still receive the
    // already-minted `lp_cli_*` on a transient DB blip during that
    // follow-up UPDATE.
    const app = await buildApp();
    const issued = await issueCode(app);
    const approveRes = await postJson(app, DEVICE_CODE_PATHS.APPROVE, {
      user_code: issued.user_code,
    });
    expect(approveRes.status).toBe(200);

    attachThrowsOnce = true;
    const claim = await postJson(app, DEVICE_CODE_PATHS.TOKEN, {
      grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
      device_code: issued.device_code,
    });
    expect(claim.status).toBe(200);
    const body = (await claim.json()) as { access_token: string };
    expect(body.access_token.startsWith("lp_cli_")).toBe(true);
    // Row is consumed (from the CAS claim) but bound_token_id never
    // got attached — intentional, and the token is still usable.
    const stored = deviceStore.get(issued.device_code)!;
    expect(stored.status).toBe("consumed");
    expect(stored.bound_token_id).toBeNull();
  });

  test("surfaces CliTokenAdminError from the minter instead of a generic 500", async () => {
    // Dedicated app whose minter throws the same error the real
    // `createCliTokenForUser` raises when a user is over the token quota.
    const { registerDeviceAuthRoutes } = await import(
      "../../src/routes/auth-device"
    );
    const { CliTokenAdminError } = await import("../../src/services/cli/tokens");
    const throwingApp = new Hono<AppEnv>();
    throwingApp.use("*", gzipMiddleware());
    registerDeviceAuthRoutes(throwingApp, {
      createCliToken: async () => {
        throw new CliTokenAdminError(
          409,
          "Maximum active CLI tokens reached for this user",
        );
      },
    });

    const issued = await issueCode(throwingApp);
    const approveRes = await postJson(throwingApp, DEVICE_CODE_PATHS.APPROVE, {
      user_code: issued.user_code,
    });
    expect(approveRes.status).toBe(200);

    const res = await postJson(throwingApp, DEVICE_CODE_PATHS.TOKEN, {
      grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
      device_code: issued.device_code,
    });
    expect(res.status).toBe(409);
    const body = (await res.json()) as { detail: string };
    expect(body.detail).toContain("Maximum active CLI tokens");

    // Compensation: the claim has been reverted so the row is back to
    // `approved` — the CLI's next poll (after the operator frees a
    // quota slot) can retry without burning the one-shot grant.
    const stored = deviceStore.get(issued.device_code)!;
    expect(stored.status).toBe("approved");
    expect(stored.consumed_at).toBeNull();
    expect(stored.bound_token_id).toBeNull();
  });

  test("concurrent polls on an approved row mint exactly one token (claim-before-mint)", async () => {
    const app = await buildApp();
    const issued = await issueCode(app);

    const approveRes = await postJson(app, DEVICE_CODE_PATHS.APPROVE, {
      user_code: issued.user_code,
    });
    expect(approveRes.status).toBe(200);

    // Two concurrent /token polls racing on the same approved row.
    const [a, b] = await Promise.all([
      postJson(app, DEVICE_CODE_PATHS.TOKEN, {
        grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
        device_code: issued.device_code,
      }),
      postJson(app, DEVICE_CODE_PATHS.TOKEN, {
        grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
        device_code: issued.device_code,
      }),
    ]);

    const statuses = [a.status, b.status].sort();
    expect(statuses).toEqual([200, 400]);

    // Crucially, only one token was minted — the losing poll returns
    // expired BEFORE ever reaching the mint path.
    expect(mintCount).toBe(1);

    const stored = deviceStore.get(issued.device_code)!;
    expect(stored.status).toBe("consumed");
    expect(stored.bound_token_id).toBe("tok-1");
  });
});

// ---------------------------------------------------------------------------
// /approve
// ---------------------------------------------------------------------------

describe(`POST ${DEVICE_CODE_PATHS.APPROVE}`, () => {
  test("returns 422 for a wrong-length user_code", async () => {
    const app = await buildApp();
    const res = await postJson(app, DEVICE_CODE_PATHS.APPROVE, {
      user_code: "ABC",
    });
    expect(res.status).toBe(422);
  });

  test("normalizes dashes / lowercase before lookup", async () => {
    const app = await buildApp();
    const issued = await issueCode(app);
    // Insert a mixed-case-with-dash variant into the request.
    const half = issued.user_code.length / 2;
    const dashed =
      issued.user_code.slice(0, half).toLowerCase() +
      "-" +
      issued.user_code.slice(half).toLowerCase();
    const res = await postJson(app, DEVICE_CODE_PATHS.APPROVE, {
      user_code: dashed,
    });
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ ok: true, user_code: issued.user_code });
  });

  test("rejects a user_code that doesn't match any pending row", async () => {
    const app = await buildApp();
    const res = await postJson(app, DEVICE_CODE_PATHS.APPROVE, {
      user_code: "ZZZZZZZZ",
    });
    expect(res.status).toBe(404);
  });

  test("rejects approving the same user_code twice", async () => {
    const app = await buildApp();
    const issued = await issueCode(app);
    const first = await postJson(app, DEVICE_CODE_PATHS.APPROVE, {
      user_code: issued.user_code,
    });
    expect(first.status).toBe(200);
    const second = await postJson(app, DEVICE_CODE_PATHS.APPROVE, {
      user_code: issued.user_code,
    });
    // Second click no longer finds a pending row → 404.
    expect(second.status).toBe(404);
  });
});

// ---------------------------------------------------------------------------
// CLI-token-auth rejection on /approve
// ---------------------------------------------------------------------------
//
// Mirrors the guard at services/backend/src/routes/cli/tokens.ts:73.
// Building a separate app instance with AUTH_BYPASS off and a synthetic
// CLI-token caller is heavier than this surface warrants; the unit-level
// service tests cover the underlying authorization branch. Documenting
// the guard here so future readers know it's intentionally not e2e tested
// in this file.

describe("CLI-token caller cannot approve device pairings", () => {
  test("approve route delegates to requireJwtUser() — same guard as /api/cli/tokens", async () => {
    // Bypass session always reports source="bypass", so this assertion
    // is structural: confirm the route imports + uses the canonical
    // requireJwtUser helper from middleware/auth.ts (which the
    // /api/cli/tokens routes share).
    const fs = await import("node:fs/promises");
    const src = await fs.readFile(
      `${process.cwd()}/src/routes/auth-device.ts`,
      "utf8",
    );
    expect(src).toContain("requireJwtUser(c)");
  });
});
