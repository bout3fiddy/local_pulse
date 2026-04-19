import { describe, expect, test } from "bun:test";

import { loadProfile } from "../src/core/profile";
import { executeSentryCommand } from "../src/providers/sentry";
import type { CommandRunResult, CommandRunner } from "../src/core/runner";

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

describe("sentry provider", () => {
  test("uses API counts and issues with CLI auth info", async () => {
    const profile = await loadProfile("production", baseEnv);
    const runner = new FakeRunner({
      "sentry-cli info": {
        command: [],
        durationMs: 1,
        exitCode: 0,
        stderr: "",
        stdout: [
          "Sentry Server: https://sentry.io",
          "Default Organization: local-pulse",
          "Default Project: frontend",
          "",
          "Authentication Info:",
          "  Method: Auth Token",
          "  User: ops@example.com",
          "  Scopes:",
          "    - event:read",
          "    - project:read",
        ].join("\n"),
        timedOut: false,
      },
    });
    const fetchImpl: typeof fetch = async (input) => {
      const url = String(input);
      if (url.includes("/stats/")) {
        return new Response(JSON.stringify([[1773273600, 4], [1773277200, 1]]), { status: 200 });
      }
      if (url.includes("/issues/")) {
        return new Response(
          JSON.stringify([
            {
              count: "5",
              firstSeen: "2026-03-12T00:00:00Z",
              id: "101",
              lastSeen: "2026-03-12T00:10:00Z",
              level: "error",
              permalink: "https://example.com/issue/101",
              shortId: "FRONTEND-101",
              status: "unresolved",
              title: "Boom",
              userCount: 2,
            },
          ]),
          { status: 200 },
        );
      }
      throw new Error(`Unexpected URL ${url}`);
    };

    const execution = await executeSentryCommand("counts", {
      backend: "auto",
      compareWindow: null,
      depth: "standard",
      fetchImpl,
      now: new Date("2026-03-12T12:00:00.000Z"),
      profile,
      runner,
      timeoutSeconds: 5,
      window: {
        end: new Date("2026-03-12T12:00:00.000Z"),
        label: "test",
        start: new Date("2026-03-11T12:00:00.000Z"),
        strategy: "explicit",
        timezone: "UTC",
      },
    });

    expect(execution.section.status).toBe("ok");
    expect((execution.data.received as number)).toBe(5);
    expect((execution.data.topIssues as Array<{ shortId: string }>)[0]?.shortId).toBe("FRONTEND-101");
  });

  test("falls back to sentry-cli for releases when the API is empty", async () => {
    const profile = await loadProfile("production", baseEnv);
    const runner = new FakeRunner({
      "sentry-cli info": {
        command: [],
        durationMs: 1,
        exitCode: 0,
        stderr: "",
        stdout: "Sentry Server: https://sentry.io\nDefault Organization: local-pulse\nDefault Project: frontend\n\nAuthentication Info:\n  Method: Auth Token\n  User: ops@example.com\n",
        timedOut: false,
      },
      "sentry-cli releases list --org local-pulse --project frontend --raw": {
        command: [],
        durationMs: 1,
        exitCode: 0,
        stderr: "",
        stdout: "frontend-001\nfrontend-000",
        timedOut: false,
      },
    });
    const fetchImpl: typeof fetch = async (input) => {
      const url = String(input);
      if (url.endsWith("/projects/local-pulse/frontend/")) {
        return new Response(JSON.stringify({ id: "451", name: "frontend", platform: "javascript-node", slug: "frontend" }), { status: 200 });
      }
      if (url.includes("/organizations/local-pulse/releases/")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      throw new Error(`Unexpected URL ${url}`);
    };

    const execution = await executeSentryCommand("releases", {
      backend: "auto",
      compareWindow: null,
      depth: "standard",
      fetchImpl,
      now: new Date("2026-03-12T12:00:00.000Z"),
      profile,
      runner,
      timeoutSeconds: 5,
      window: null,
    });

    expect(execution.section.backend).toBe("cli");
    expect((execution.data.releases as Array<{ version: string }>)[0]?.version).toBe("frontend-001");
  });
});
