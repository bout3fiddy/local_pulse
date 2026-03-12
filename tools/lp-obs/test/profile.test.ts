import { describe, expect, test } from "bun:test";

import { loadProfile } from "../src/core/profile";

describe("profile loading", () => {
  test("loads the production profile and resolves env aliases", async () => {
    const profile = await loadProfile("production", {
      SENTRY_ORG: "local-pulse",
      SENTRY_PROJECT: "frontend",
      SENTRY_AUTH_TOKEN: "token",
      DATABASE_URL: "postgres://example.com/db",
      CLOUDFLARE_API_TOKEN: "cf-token",
      CLOUDFLARE_ACCOUNT_ID: "account",
      CLOUDFLARE_ZONE_ID: "zone",
      RAILWAY_API_TOKEN: "railway",
    });

    expect(profile.config.railway.defaultServices).toEqual([
      "frontend",
      "enrichment-worker",
      "queue-worker",
    ]);
    expect(profile.missingEnvRefs).toHaveLength(1);
    expect(profile.missingEnvRefs[0]?.key).toBe("sentry.apiBaseUrl");
    expect(profile.resolvedEnv["sentry.orgSlug"]).toBe("local-pulse");
  });

  test("records missing env-backed fields without failing schema validation", async () => {
    const profile = await loadProfile("production", {});
    expect(profile.missingEnvRefs.map((entry) => entry.key)).toContain("postgres.databaseUrl");
    expect(profile.config.postgres.validationTables).toEqual([
      "public.posters",
      "public.events",
      "public.entities",
    ]);
  });
});
