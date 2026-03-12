import { describe, expect, test } from "bun:test";

import { loadProfile } from "../src/core/profile";
import { executeInfraReport } from "../src/reports/infra";
import { freshness, makeSection } from "../src/core/result";
import type { ProviderExecution } from "../src/core/provider";

const baseEnv = {
  CLOUDFLARE_ACCOUNT_ID: "account",
  CLOUDFLARE_API_TOKEN: "cf-token",
  CLOUDFLARE_ZONE_ID: "zone",
  DATABASE_URL: "postgres://example.com/db",
  RAILWAY_API_TOKEN: "railway",
  SENTRY_AUTH_TOKEN: "token",
  SENTRY_ORG: "local-pulse",
  SENTRY_PROJECT: "frontend",
};

function providerExecution(sectionId: string, title: string, summary: string, data: Record<string, unknown>, status: "ok" | "partial" | "unavailable" = "ok"): ProviderExecution {
  const section = makeSection({
    id: sectionId,
    title,
    status,
    source: sectionId.startsWith("railway") ? "railway-cli" : sectionId.startsWith("postgres") ? "postgres-direct" : sectionId.startsWith("sentry") ? "sentry-api" : "cloudflare-graphql",
    backend: sectionId.startsWith("railway") ? "cli" : sectionId.startsWith("postgres") ? "bun-sql" : "api",
    summary,
    freshness: freshness("fresh", "test", { observedAt: "2026-03-12T12:00:00.000Z", maxAgeSeconds: 60 }),
    warnings: [],
    errors: [],
    data,
  });

  return {
    data,
    freshness: section.freshness,
    section,
    summary,
    warnings: [],
  };
}

describe("infra report", () => {
  test("builds a success-path report envelope", async () => {
    const profile = await loadProfile("production", baseEnv);
    const report = await executeInfraReport({
      context: {
        commandPath: ["report", "infra"],
        invokedAt: "2026-03-12T12:00:00.000Z",
        options: {
          backend: "auto",
          depth: "standard",
          format: "json",
          strict: false,
          timeoutSeconds: 5,
        },
        profile: {
          name: profile.config.name,
          path: profile.path,
          source: profile.source,
          timezone: profile.config.timezone,
        },
        schemaVersion: "1.0.0",
        window: {
          compareMode: "previous",
          compareWindow: {
            end: "2026-03-12T05:00:00.000Z",
            label: "compare",
            start: "2026-03-12T00:00:00.000Z",
          },
          end: "2026-03-12T10:00:00.000Z",
          label: "primary",
          start: "2026-03-12T05:00:00.000Z",
          strategy: "explicit",
          timezone: "UTC",
        },
      },
      dependencies: {
        cloudflareExecutor: async (command) =>
          command === "traffic"
            ? providerExecution("cloudflare-traffic", "Cloudflare traffic", "Traffic healthy.", {
                anomalies: { edge5xxCount: 0 },
                current: { statusMix: [{ count: 10, statusCode: 200 }] },
              })
            : providerExecution("cloudflare-edge-errors", "Cloudflare edge errors", "No edge errors.", { current: { rows: [] } }),
        postgresExecutor: async (command) =>
          providerExecution(
            `postgres-${command}`,
            `Postgres ${command}`,
            command === "events" ? "Events healthy." : "Postgres healthy.",
            command === "events" ? { inventory: { total_events: 10, upcoming_events: 4 } } : { timestamps: { max_event_datetime: "2026-03-15T00:00:00Z" } },
          ),
        railwayExecutor: async (command) =>
          providerExecution(
            `railway-${command}`,
            `Railway ${command}`,
            command === "health" ? "Railway healthy." : `${command} fetched.`,
            command === "health" ? { services: [{ status: "SUCCESS", stopped: false }] } : command === "logs" ? { logsByService: [] } : {},
          ),
        sentryExecutor: async (command) =>
          providerExecution(
            `sentry-${command}`,
            `Sentry ${command}`,
            command === "counts" ? "No active issues." : "Issue drill-down.",
            command === "counts" ? { issues: [], topIssues: [] } : { issues: [] },
          ),
      },
      fetchImpl: async () => new Response("ok", { status: 200 }),
      now: new Date("2026-03-12T12:00:00.000Z"),
      profile,
    });

    expect(report.sections.map((section) => section.id)).toEqual([
      "preflight",
      "railway",
      "cloudflare",
      "sentry",
      "postgres",
      "events",
    ]);
    expect(report.summary).toContain("healthy");
    expect(report).toMatchSnapshot("report-infra-success-path");
  });

  test("triggers drill-down sections when anomalies are present", async () => {
    const profile = await loadProfile("production", baseEnv);
    const calls: string[] = [];
    const report = await executeInfraReport({
      context: {
        commandPath: ["report", "infra"],
        invokedAt: "2026-03-12T12:00:00.000Z",
        options: {
          backend: "auto",
          depth: "standard",
          format: "json",
          strict: false,
          timeoutSeconds: 5,
        },
        profile: {
          name: profile.config.name,
          path: profile.path,
          source: profile.source,
          timezone: profile.config.timezone,
        },
        schemaVersion: "1.0.0",
        window: {
          compareMode: "previous",
          compareWindow: null,
          end: "2026-03-12T10:00:00.000Z",
          label: "primary",
          start: "2026-03-12T05:00:00.000Z",
          strategy: "explicit",
          timezone: "UTC",
        },
      },
      dependencies: {
        cloudflareExecutor: async (command) => {
          calls.push(`cloudflare:${command}`);
          return command === "traffic"
            ? providerExecution("cloudflare-traffic", "Cloudflare traffic", "Traffic degraded.", {
                anomalies: { edge5xxCount: 8 },
                current: { statusMix: [{ count: 8, statusCode: 504 }] },
              })
            : providerExecution("cloudflare-edge-errors", "Cloudflare edge errors", "Edge errors fetched.", { current: { rows: [{ count: 8, path: "/health" }] } });
        },
        postgresExecutor: async (command) => providerExecution(`postgres-${command}`, `Postgres ${command}`, "postgres", {}),
        railwayExecutor: async (command) => {
          calls.push(`railway:${command}`);
          return providerExecution(`railway-${command}`, `Railway ${command}`, "railway", command === "health" ? { services: [{ status: "FAILED", stopped: false }] } : { logsByService: [{}] });
        },
        sentryExecutor: async (command) => {
          calls.push(`sentry:${command}`);
          return command === "counts"
            ? providerExecution("sentry-counts", "Sentry counts", "issues present", { issues: [{ shortId: "X-1" }], topIssues: [{ shortId: "X-1" }] })
            : providerExecution("sentry-issues", "Sentry issues", "drill-down", { issues: [{ shortId: "X-1" }] });
        },
      },
      fetchImpl: async () => new Response("ok", { status: 200 }),
      now: new Date("2026-03-12T12:00:00.000Z"),
      profile,
    });

    expect(calls).toContain("cloudflare:edge-errors");
    expect(calls).toContain("railway:logs");
    expect(calls).toContain("sentry:issues");
    expect(report.data).toEqual({
      anomalyTriggers: {
        cloudflareEdgeErrors: true,
        railwayLogs: true,
        sentryIssues: true,
      },
    });
    expect(report).toMatchSnapshot("report-infra-anomaly-path");
  });
});
