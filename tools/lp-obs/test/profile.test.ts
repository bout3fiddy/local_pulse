import { describe, expect, test } from "bun:test";
import { rm, writeFile } from "node:fs/promises";
import path from "node:path";

import { loadProfile } from "../src/core/profile";

function buildProfilePayload() {
  return {
    schemaVersion: "1.0.0",
    name: "invalid",
    description: "invalid test profile",
    timezone: "UTC",
    defaults: {
      format: "json",
      timeoutSeconds: 10,
      strict: false,
      compare: "previous",
      depth: "standard",
      backend: "auto",
    },
    railway: {
      projectName: "localpulse",
      environmentName: "production",
      defaultServices: ["frontend"],
      healthcheckServices: ["frontend"],
      databaseServiceName: "Postgres-DMF1",
      apiTokenEnv: "RAILWAY_API_TOKEN",
    },
    cloudflare: {
      apiTokenEnv: "CLOUDFLARE_API_TOKEN",
      accountIdEnv: "CLOUDFLARE_ACCOUNT_ID",
      zoneIdEnv: "CLOUDFLARE_ZONE_ID",
      primaryDataset: "httpRequestsAdaptiveGroups",
    },
    postgres: {
      databaseUrlEnv: "DATABASE_URL",
      validationTables: ["public.posters", "public.events", "public.entities"],
      bridgeProvider: "railway",
      bridgeServiceName: "Postgres-DMF1",
      applicationName: "lp-obs",
      sslMode: "require",
      connectTimeoutSeconds: 10,
    },
    sentry: {
      apiBaseUrlEnv: ["SENTRY_API_BASE_URL", "SENTRY_BASE_URL"],
      fallbackApiBaseUrl: "https://sentry.io/api/0",
      orgSlugEnv: "SENTRY_ORG",
      projectSlugEnv: "SENTRY_PROJECT",
      environment: "production",
      apiTokenEnv: "SENTRY_AUTH_TOKEN",
      topIssuesLimit: 10,
    },
    healthChecks: [
      {
        id: "frontend",
        label: "Frontend health",
        url: "https://localpulse.nl/health",
        expectedStatus: 200,
      },
    ],
  };
}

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

  test("fails with a structured validation error when healthChecks is not an array", async () => {
    const profileName = "__invalid_healthchecks__";
    const profilePath = path.resolve(import.meta.dir, `../profiles/${profileName}.json`);
    const payload = {
      ...buildProfilePayload(),
      healthChecks: null,
    };

    await writeFile(profilePath, JSON.stringify(payload), "utf8");

    try {
      await expect(loadProfile(profileName, {})).rejects.toThrow("healthChecks must be an array");
    } finally {
      await rm(profilePath, { force: true });
    }
  });

  for (const section of ["railway", "cloudflare", "postgres", "sentry"] as const) {
    test(`fails with a structured validation error when ${section} is missing`, async () => {
      const profileName = `__missing_${section}__`;
      const profilePath = path.resolve(import.meta.dir, `../profiles/${profileName}.json`);
      const payload = buildProfilePayload() as Record<string, unknown>;
      delete payload[section];

      await writeFile(profilePath, JSON.stringify(payload), "utf8");

      try {
        await expect(loadProfile(profileName, {})).rejects.toThrow(`${section} must be present`);
      } finally {
        await rm(profilePath, { force: true });
      }
    });
  }
});
