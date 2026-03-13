import { describe, expect, test } from "bun:test";

import { loadProfile } from "../src/core/profile";
import { buildPostgresConnectionOptions, discoverPostgresCandidates, executePostgresCommand } from "../src/providers/postgres";
import type { CommandRunResult, CommandRunner } from "../src/core/runner";

const baseEnv = {
  CLOUDFLARE_ACCOUNT_ID: "account",
  CLOUDFLARE_API_TOKEN: "cf-token",
  CLOUDFLARE_ZONE_ID: "zone",
  DATABASE_URL: "postgres://ambient.local/db",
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

function createFakeSqlFactory(validUrl: string) {
  return {
    create(url: string) {
      const tag = async (strings: TemplateStringsArray, ...values: unknown[]) => {
        const sql = strings.join(" ");
        if (sql.includes("current_database")) {
          return [
            {
              current_database: url === validUrl ? "localpulse" : "postgres",
              current_schema: "public",
              current_user: "postgres",
            },
          ];
        }
        if (sql.includes("to_regclass")) {
          const tableName = values[0] as string;
          return [{ relation: url === validUrl ? tableName.split(".").at(-1) : null }];
        }
        if (sql.includes("information_schema.columns")) {
          return [
            { column_name: "created_at" },
            { column_name: "updated_at" },
            { column_name: "event_datetime" },
            { column_name: "poster_id" },
            { column_name: "location" },
            { column_name: "title" },
            { column_name: "description" },
            { column_name: "performers" },
            { column_name: "pricing" },
          ];
        }
        throw new Error(`Unexpected query for ${url}: ${sql}`);
      };

      return Object.assign(tag, {
        close: async () => undefined,
        reserve: async () =>
          Object.assign(tag, {
            release: () => undefined,
          }),
        unsafe: async () => [],
      });
    },
  };
}

describe("postgres provider", () => {
  test("builds safe connection options", async () => {
    const profile = await loadProfile("production", baseEnv);
    const options = buildPostgresConnectionOptions(profile, "postgres://db.example.com/localpulse");

    expect(options.connection?.application_name).toBe("lp-obs");
    expect(options.connection?.options).toContain("default_transaction_read_only=on");
    expect(options.connectionTimeout).toBe(10);
    expect(options.ssl).toEqual({ rejectUnauthorized: true });
  });

  test("disables TLS for localhost targets even when the profile prefers SSL", async () => {
    const profile = await loadProfile("production", baseEnv);
    const options = buildPostgresConnectionOptions(profile, "postgres://127.0.0.1/localpulse");

    expect(options.ssl).toBe(false);
  });

  test("discovers Railway database candidates before ambient env", async () => {
    const profile = await loadProfile("production", baseEnv);
    const runner = new FakeRunner({
      "railway variable list --service Postgres-DMF1 --environment production --json": {
        command: [],
        durationMs: 1,
        exitCode: 0,
        stderr: "",
        stdout: JSON.stringify({
          DATABASE_PUBLIC_URL: "postgres://public.railway/db",
          DATABASE_URL: "postgres://internal.railway/db",
        }),
        timedOut: false,
      },
      "railway variable list --service frontend --environment production --json": {
        command: [],
        durationMs: 1,
        exitCode: 0,
        stderr: "",
        stdout: JSON.stringify({ DATABASE_URL: "postgres://app.railway/db" }),
        timedOut: false,
      },
      "railway variable list --service enrichment-worker --environment production --json": {
        command: [],
        durationMs: 1,
        exitCode: 0,
        stderr: "",
        stdout: JSON.stringify({ DATABASE_URL: "postgres://app.railway/db" }),
        timedOut: false,
      },
      "railway variable list --service queue-worker --environment production --json": {
        command: [],
        durationMs: 1,
        exitCode: 0,
        stderr: "",
        stdout: JSON.stringify({ DATABASE_URL: "postgres://queue.railway/db" }),
        timedOut: false,
      },
    });

    const candidates = await discoverPostgresCandidates(profile, runner, 5);
    expect(candidates[0]?.serviceName).toBe("Postgres-DMF1");
    expect(candidates[0]?.key).toBe("DATABASE_PUBLIC_URL");
    expect(candidates.at(-1)?.source).toBe("env");
  });

  test("fails closed onto the validated Railway candidate", async () => {
    const profile = await loadProfile("production", baseEnv);
    const validUrl = "postgres://public.railway/db";
    const runner = new FakeRunner({
      "railway variable list --service Postgres-DMF1 --environment production --json": {
        command: [],
        durationMs: 1,
        exitCode: 0,
        stderr: "",
        stdout: JSON.stringify({
          DATABASE_PUBLIC_URL: validUrl,
        }),
        timedOut: false,
      },
      "railway variable list --service frontend --environment production --json": {
        command: [],
        durationMs: 1,
        exitCode: 0,
        stderr: "",
        stdout: JSON.stringify({ DATABASE_URL: "postgres://wrong.local/db" }),
        timedOut: false,
      },
      "railway variable list --service enrichment-worker --environment production --json": {
        command: [],
        durationMs: 1,
        exitCode: 0,
        stderr: "",
        stdout: JSON.stringify({}),
        timedOut: false,
      },
      "railway variable list --service queue-worker --environment production --json": {
        command: [],
        durationMs: 1,
        exitCode: 0,
        stderr: "",
        stdout: JSON.stringify({}),
        timedOut: false,
      },
    });

    const execution = await executePostgresCommand(
      "validate",
      {
        backend: "auto",
        compareWindow: null,
        depth: "standard",
        now: new Date("2026-03-12T12:00:00.000Z"),
        profile,
        runner,
        timeoutSeconds: 5,
        window: null,
      },
      {
        runner,
        sqlFactory: createFakeSqlFactory(validUrl),
      },
    );

    expect(execution.section.available).toBe(true);
    expect(execution.summary).toContain("Validated Local Pulse tables");
    expect((execution.data.selected as { candidate: { serviceName: string } }).candidate.serviceName).toBe("Postgres-DMF1");
  });
});
