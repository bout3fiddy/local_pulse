import { describe, expect, test } from "bun:test";

import { loadProfile } from "../src/core/profile";
import type { CommandRunner, CommandRunResult } from "../src/core/runner";
import { executeRailwayCommand, normalizeVariableEntries, parseRailwayJsonLines } from "../src/providers/railway";

class FakeRunner implements CommandRunner {
  constructor(private readonly responses: Record<string, CommandRunResult>) {}

  async run(options: { command: string[] }): Promise<CommandRunResult> {
    const key = options.command.join(" ");
    const response = this.responses[key];
    if (!response) {
      throw new Error(`Missing fake response for ${key}`);
    }

    return response;
  }
}

const baseEnv = {
  SENTRY_ORG: "local-pulse",
  SENTRY_PROJECT: "frontend",
  SENTRY_AUTH_TOKEN: "token",
  DATABASE_URL: "postgres://example.com/db",
  CLOUDFLARE_API_TOKEN: "cf-token",
  CLOUDFLARE_ACCOUNT_ID: "account",
  CLOUDFLARE_ZONE_ID: "zone",
  RAILWAY_API_TOKEN: "railway",
};

describe("railway provider", () => {
  test("parses line-delimited Railway logs", () => {
    expect(
      parseRailwayJsonLines(
        [
          '{"message":"hello","timestamp":"2026-03-12T12:00:00Z","level":"info"}',
          '{"message":"warn","timestamp":"2026-03-12T12:01:00Z","level":"warn"}',
        ].join("\n"),
      ),
    ).toHaveLength(2);
  });

  test("redacts Railway variable values", () => {
    expect(
      normalizeVariableEntries([
        { name: "DATABASE_URL", value: "postgres://secret" },
        { key: "API_TOKEN", value: "abc123" },
      ]),
    ).toEqual([
      { key: "DATABASE_URL", value: "<redacted>", source: null },
      { key: "API_TOKEN", value: "<redacted>", source: null },
    ]);
  });

  test("maps health data from status plus service status", async () => {
    const profile = await loadProfile("production", baseEnv);
    const runner = new FakeRunner({
      "railway status --json": {
        command: ["railway", "status", "--json"],
        stdout: JSON.stringify({
          environments: {
            edges: [
              {
                node: {
                  name: "production",
                  serviceInstances: {
                    edges: [
                      {
                        node: {
                          serviceName: "frontend",
                          serviceId: "svc-1",
                          latestDeployment: {
                            id: "dep-1",
                            status: "SUCCESS",
                            createdAt: "2026-03-12T00:35:41.762Z",
                            meta: {
                              cliMessage: "release: test",
                              serviceManifest: {
                                deploy: {
                                  healthcheckPath: "/health",
                                },
                              },
                            },
                          },
                          domains: {
                            customDomains: [{ domain: "localpulse.nl" }],
                            serviceDomains: [],
                          },
                          source: { repo: "bout3fiddy/local_pulse" },
                          startCommand: null,
                        },
                      },
                    ],
                  },
                },
              },
            ],
          },
        }),
        stderr: "",
        exitCode: 0,
        timedOut: false,
        durationMs: 1,
      },
      "railway service status --all --environment production --json": {
        command: ["railway", "service", "status", "--all", "--environment", "production", "--json"],
        stdout: JSON.stringify([
          {
            id: "svc-1",
            name: "frontend",
            deploymentId: "dep-1",
            status: "SUCCESS",
            stopped: false,
          },
        ]),
        stderr: "",
        exitCode: 0,
        timedOut: false,
        durationMs: 1,
      },
    });

    const execution = await executeRailwayCommand("health", {
      profile,
      timeoutSeconds: 5,
      window: null,
      runner,
    });

    expect(execution.section.status).toBe("ok");
    const services = (execution.section.data as { services: Array<{ healthcheckUrls: string[] }> }).services;
    expect(services[0]?.healthcheckUrls).toEqual(["https://localpulse.nl/health"]);
  });

  test("maps CLI failures into structured warnings", async () => {
    const profile = await loadProfile("production", baseEnv);
    const runner = new FakeRunner({
      "railway deployment list --service frontend --environment production --limit 5 --json": {
        command: [],
        stdout: "",
        stderr: "authentication required",
        exitCode: 1,
        timedOut: false,
        durationMs: 1,
      },
      "railway deployment list --service enrichment-worker --environment production --limit 5 --json": {
        command: [],
        stdout: JSON.stringify([]),
        stderr: "",
        exitCode: 0,
        timedOut: false,
        durationMs: 1,
      },
      "railway deployment list --service queue-worker --environment production --limit 5 --json": {
        command: [],
        stdout: JSON.stringify([]),
        stderr: "",
        exitCode: 0,
        timedOut: false,
        durationMs: 1,
      },
      "railway deployment list --service Postgres-DMF1 --environment production --limit 5 --json": {
        command: [],
        stdout: JSON.stringify([]),
        stderr: "",
        exitCode: 0,
        timedOut: false,
        durationMs: 1,
      },
    });

    const execution = await executeRailwayCommand("deploys", {
      profile,
      timeoutSeconds: 5,
      window: null,
      runner,
    });

    expect(execution.section.status).toBe("partial");
    expect(execution.warnings[0]?.code).toBe("RAILWAY_CLI_FAILED");
  });
});
