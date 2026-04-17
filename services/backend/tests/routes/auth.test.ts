/**
 * `GET /api/auth/config` — byte-shape tests.
 *
 * Mirrors `AuthConfig` from `@localpulse/api-contracts`. Exercises both the
 * "bypass off" and "bypass on" branches by flipping env flags the same way
 * `public_runtime/config.get_auth_config_values` does.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import {
  AuthConfigSchema,
  type AuthConfig,
} from "@localpulse/api-contracts";

import { resetSettingsForTesting } from "../../src/config/env";
import { resetBypassWarningForTesting } from "../../src/auth/bypass";
import { registerAuthRoutes } from "../../src/routes/auth";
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
    AUTH_PROVIDER: "hanko",
    HANKO_API_URL: "https://hanko.example.com",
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
    HANKO_API_URL: undefined,
    AUTH_PROVIDER: undefined,
  });
});

describe("GET /api/auth/config", () => {
  test("bypass-off payload carries provider + provider_config only", async () => {
    const app = new Hono<AppEnv>();
    registerAuthRoutes(app);
    const res = await app.request("/api/auth/config");
    expect(res.status).toBe(200);
    const body = (await res.json()) as AuthConfig;
    expect(AuthConfigSchema.safeParse(body).success).toBe(true);
    expect(body.provider).toBe("hanko");
    expect(body.provider_config).toEqual({
      api_url: "https://hanko.example.com",
    });
    expect(body.auth_bypass).toBeUndefined();
    expect(body.auth_bypass_user).toBeUndefined();
    expect(body.auth_bypass_token).toBeUndefined();
  });

  test("bypass-on payload includes bypass user + token", async () => {
    setEnv({
      ENVIRONMENT: "test",
      OBSERVABILITY_PROVIDER: "noop",
      SITE_URL: "http://localhost:8000",
      AUTH_PROVIDER: "hanko",
      HANKO_API_URL: "https://hanko.example.com",
      LOCAL_MODE: "true",
      AUTH_BYPASS: "true",
      AUTH_BYPASS_IN_TESTS: "true",
      AUTH_BYPASS_USER_EMAIL: "dev@example.com",
      AUTH_BYPASS_USER_ID: "00000000-0000-0000-0000-000000000111",
      AUTH_BYPASS_TOKEN: "dev-token",
    });
    const app = new Hono<AppEnv>();
    registerAuthRoutes(app);
    const res = await app.request("/api/auth/config");
    expect(res.status).toBe(200);
    const body = (await res.json()) as AuthConfig;
    expect(AuthConfigSchema.safeParse(body).success).toBe(true);
    expect(body.provider).toBe("hanko");
    expect(body.auth_bypass).toBe(true);
    expect(body.auth_bypass_user).toEqual({
      id: "00000000-0000-0000-0000-000000000111",
      email: "dev@example.com",
    });
    expect(body.auth_bypass_token).toBe("dev-token");
  });

  test("non-hanko provider drops provider_config.api_url", async () => {
    setEnv({
      ENVIRONMENT: "test",
      OBSERVABILITY_PROVIDER: "noop",
      SITE_URL: "http://localhost:8000",
      AUTH_PROVIDER: "other",
      HANKO_API_URL: "https://hanko.example.com",
    });
    const app = new Hono<AppEnv>();
    registerAuthRoutes(app);
    const res = await app.request("/api/auth/config");
    const body = (await res.json()) as AuthConfig;
    expect(body.provider).toBe("other");
    expect(body.provider_config).toEqual({});
  });
});
