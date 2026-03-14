import { describe, expect, test } from "bun:test";

import { loadProfile } from "../src/core/profile";
import { executeCloudflareCommand, buildCloudflareEdgeErrorsQuery, buildCloudflareTrafficQuery, splitCloudflareWindow, summarizeCloudflareCapability } from "../src/providers/cloudflare";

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

describe("cloudflare provider", () => {
  test("splits windows by max duration", () => {
    const chunks = splitCloudflareWindow(
      new Date("2026-03-10T00:00:00.000Z"),
      new Date("2026-03-12T00:00:00.000Z"),
      86_400,
    );

    expect(chunks).toHaveLength(2);
    expect(chunks[0]?.start.toISOString()).toBe("2026-03-10T00:00:00.000Z");
    expect(chunks[1]?.end.toISOString()).toBe("2026-03-12T00:00:00.000Z");
  });

  test("renders traffic and edge-error queries with explicit orderBy and limits", () => {
    const trafficQuery = buildCloudflareTrafficQuery("datetimeHour", 24);
    const edgeErrorQuery = buildCloudflareEdgeErrorsQuery();

    expect(trafficQuery).toContain("orderBy: [count_DESC]");
    expect(trafficQuery).toContain("orderBy: [datetimeHour_ASC]");
    expect(trafficQuery).toContain("confidence(level: 0.95)");
    expect(edgeErrorQuery).toContain("edgeResponseStatus_geq: 500");
    expect(edgeErrorQuery).toContain("limit: 20");
  });

  test("surfaces missing capability fields as diagnostics", () => {
    const diagnostics = summarizeCloudflareCapability({
      accountValidated: true,
      zoneValidated: true,
      settings: {
        enabled: true,
        availableFields: ["count"],
        maxDuration: 86_400,
        maxNumberOfFields: 40,
        maxPageSize: 10_000,
        notOlderThan: 691_200,
      },
      introspection: {
        confidenceFields: [],
        datasetFields: ["count"],
        filterFields: ["datetime_geq"],
      },
    });

    expect(diagnostics.map((entry) => entry.code)).toContain("CLOUDFLARE_FIELD_UNAVAILABLE");
    expect(diagnostics.map((entry) => entry.code)).toContain("CLOUDFLARE_DATASET_UNAVAILABLE");
  });

  test("executes traffic against mocked GraphQL responses", async () => {
    const profile = await loadProfile("production", baseEnv);
    let callCount = 0;
    const fetchImpl: typeof fetch = async () => {
      callCount += 1;

      if (callCount === 1) {
        return new Response(
          JSON.stringify({
            data: {
              confidence: { fields: [{ name: "count" }] },
              dataset: { fields: [{ name: "count" }, { name: "sum" }, { name: "dimensions" }, { name: "confidence" }] },
              filter: { inputFields: [{ name: "datetime_geq" }, { name: "datetime_lt" }, { name: "edgeResponseStatus_geq" }] },
              viewer: {
                accounts: [{ accountTag: "account" }],
                zones: [
                  {
                    settings: {
                      httpRequestsAdaptiveGroups: {
                        availableFields: [
                          "count",
                          "dimensions_clientRequestPath",
                          "dimensions_edgeResponseStatus",
                          "sum_edgeResponseBytes",
                          "sum_visits",
                        ],
                        enabled: true,
                        maxDuration: 86_400,
                        maxNumberOfFields: 40,
                        maxPageSize: 10_000,
                        notOlderThan: 691_200,
                      },
                    },
                    zoneTag: "zone",
                  },
                ],
              },
            },
            errors: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      return new Response(
        JSON.stringify({
          data: {
            viewer: {
              zones: [
                {
                  statusMix: [
                    { count: 3, dimensions: { edgeResponseStatus: 200 } },
                    { count: 1, dimensions: { edgeResponseStatus: 504 } },
                  ],
                  timeSeries: [{ count: 4, dimensions: { datetimeHour: "2026-03-12T00:00:00Z" } }],
                  topPaths: [
                    {
                      count: 2,
                      dimensions: { clientRequestPath: "/health" },
                      sum: { edgeResponseBytes: 2000, visits: 1 },
                    },
                  ],
                  totals: [
                    {
                      confidence: {
                        count: {
                          estimate: 4,
                          isValid: true,
                          lower: 3,
                          sampleSize: 4,
                          upper: 5,
                        },
                        level: 0.95,
                        sum: {
                          edgeResponseBytes: {
                            estimate: 4000,
                            isValid: true,
                            lower: 3000,
                            sampleSize: 4,
                            upper: 5000,
                          },
                          visits: {
                            estimate: 2,
                            isValid: true,
                            lower: 1,
                            sampleSize: 2,
                            upper: 3,
                          },
                        },
                      },
                      count: 4,
                      sum: { edgeResponseBytes: 4000, visits: 2 },
                    },
                  ],
                },
              ],
            },
          },
          errors: null,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    };

    const execution = await executeCloudflareCommand("traffic", {
      backend: "auto",
      compareWindow: null,
      depth: "standard",
      fetchImpl,
      now: new Date("2026-03-12T01:00:00.000Z"),
      profile,
      timeoutSeconds: 5,
      window: {
        end: new Date("2026-03-12T01:00:00.000Z"),
        label: "test",
        start: new Date("2026-03-12T00:00:00.000Z"),
        strategy: "explicit",
        timezone: "UTC",
      },
    });

    expect(execution.section.status).toBe("ok");
    expect((execution.data.current as { totals: { requests: number } }).totals.requests).toBe(4);
    expect((execution.data.current as { statusMix: Array<{ statusCode: number }> }).statusMix[1]?.statusCode).toBe(504);
  });
});
