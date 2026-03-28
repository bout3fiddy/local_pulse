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

interface WorkflowLogFixture {
  artifacts?: Record<string, unknown>[];
  entities?: Record<string, unknown>[];
  events?: Record<string, unknown>[];
  latestLineage?: Record<string, unknown>;
  lineageById?: Record<string, unknown>;
  lineageByPoster?: Record<string, unknown>;
  poster?: Record<string, unknown> | null;
  publications?: Record<string, unknown>[];
  steps?: Record<string, unknown>[];
}

function createFakeSqlFactory(validUrl: string, workflowFixture: WorkflowLogFixture = {}) {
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
        if (sql.includes("from enrichment_lineages")) {
          if (sql.includes("where lineage_id =")) {
            return workflowFixture.lineageById ? [workflowFixture.lineageById] : [];
          }
          if (sql.includes("where poster_id =")) {
            return workflowFixture.lineageByPoster ? [workflowFixture.lineageByPoster] : [];
          }
          return workflowFixture.latestLineage ? [workflowFixture.latestLineage] : [];
        }
        if (sql.includes("from enrichment_step_attempts")) {
          return workflowFixture.steps ?? [];
        }
        if (sql.includes("from enrichment_artifacts")) {
          return workflowFixture.artifacts ?? [];
        }
        if (sql.includes("from enrichment_publications")) {
          return workflowFixture.publications ?? [];
        }
        if (sql.includes("from posters")) {
          return workflowFixture.poster ? [workflowFixture.poster] : [];
        }
        if (sql.includes("from events")) {
          return workflowFixture.events ?? [];
        }
        if (sql.includes("from entities")) {
          return workflowFixture.entities ?? [];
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

  test("reconstructs a durable workflow log from enrichment tables", async () => {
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
        stdout: JSON.stringify({}),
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
      "workflow-log",
      {
        backend: "auto",
        compareWindow: null,
        depth: "standard",
        lineageId: null,
        now: new Date("2026-03-28T21:00:00.000Z"),
        posterId: "93643e58-5a3c-4a7e-be85-b158737b9486",
        profile,
        runner,
        timeoutSeconds: 5,
        window: null,
      },
      {
        runner,
        sqlFactory: createFakeSqlFactory(validUrl, {
          lineageByPoster: {
            absurd_task_id: null,
            branch_key: "default",
            completed_at: "2026-03-28T20:57:56.959504Z",
            created_at: "2026-03-28T20:57:45.796287Z",
            lineage_id: "e0a49b52-0135-4b34-8cdb-6b66773628cc",
            poster_id: "93643e58-5a3c-4a7e-be85-b158737b9486",
            reason: "local_runner",
            status: "succeeded",
            target_spec_hash: "9db3eaf81e859921854905b3b515ef18a675cc54acacf6d4a3ffc5a55d2ef915",
            target_spec_json: {
              workflow_version: "absurd_v1",
            },
          },
          steps: [
            {
              artifact_id: "artifact-1",
              error_code: null,
              error_message: null,
              finished_at: "2026-03-28T20:57:45.800287Z",
              metadata_json: {},
              source_kind: "fresh",
              started_at: "2026-03-28T20:57:45.796287Z",
              status: "succeeded",
              step_key: "capture_source_snapshot",
              workflow_subject_key: null,
            },
            {
              artifact_id: "artifact-2",
              error_code: null,
              error_message: null,
              finished_at: "2026-03-28T20:57:51.916287Z",
              metadata_json: {},
              source_kind: "fresh",
              started_at: "2026-03-28T20:57:46.000287Z",
              status: "succeeded",
              step_key: "run_vision",
              workflow_subject_key: null,
            },
            {
              artifact_id: "artifact-3",
              error_code: null,
              error_message: null,
              finished_at: "2026-03-28T20:57:56.959287Z",
              metadata_json: {},
              source_kind: "fresh",
              started_at: "2026-03-28T20:57:53.928287Z",
              status: "succeeded",
              step_key: "run_copywriter",
              workflow_subject_key: null,
            },
          ],
          artifacts: [
            {
              artifact_id: "artifact-1",
              artifact_kind: "source_snapshot",
              content_hash: "hash-1",
              created_at: "2026-03-28T20:57:45.800287Z",
              metadata_json: {},
              payload_json: {},
              quality_state: "success",
              source_kind: "fresh",
              workflow_subject_key: null,
            },
            {
              artifact_id: "artifact-2",
              artifact_kind: "vision_result",
              content_hash: "hash-2",
              created_at: "2026-03-28T20:57:51.916287Z",
              metadata_json: {},
              payload_json: {},
              quality_state: "success",
              source_kind: "fresh",
              workflow_subject_key: null,
            },
            {
              artifact_id: "artifact-3",
              artifact_kind: "copywriter_output",
              content_hash: "hash-3",
              created_at: "2026-03-28T20:57:56.959287Z",
              metadata_json: {},
              payload_json: {},
              quality_state: "success",
              source_kind: "fresh",
              workflow_subject_key: null,
            },
          ],
          publications: [
            {
              created_at: "2026-03-28T20:57:56.959400Z",
              idempotency_key: "compiled-current",
              milestone_key: "compiled",
              payload_json: {},
              publication_id: "publication-1",
              selection_role: "current",
              source_artifact_id: "artifact-3",
            },
          ],
          poster: {
            compiled_at: "2026-03-28T20:57:56.922568Z",
            created_at: "2026-03-28T20:57:45.600000Z",
            enriched_at: "2026-03-28T20:57:55.000000Z",
            poster_id: "93643e58-5a3c-4a7e-be85-b158737b9486",
            status: "compiled",
            vision_status: "completed",
          },
          events: [
            {
              event_datetime: "2026-04-02T18:00:00.000Z",
              genre_tags: ["folk", "singer-songwriter"],
              location: "Cloud Nine, TivoliVredenburg, Utrecht",
              performers: ["Pitou", "Emma Hessels"],
              title: "Pitou",
              type_tags: ["concert"],
              vibe_tags: ["intimate", "serene"],
            },
          ],
          entities: [
            {
              description: null,
              entity_type: "musical_performer",
              name: "Pitou",
              workflow_subject_key: "musical-performer:pitou:role:1",
            },
            {
              description: ":)))",
              entity_type: "musical_performer",
              name: "Emma Hessels",
              workflow_subject_key: "musical-performer:emma-hessels:role:1",
            },
          ],
        }),
      },
    );

    expect(execution.section.available).toBe(true);
    expect(execution.section.id).toBe("postgres-workflow-log");
    expect(execution.summary).toContain("Duration 11.163s");
    expect(execution.data.summary).toMatchObject({
      artifactCount: 3,
      durationSeconds: 11.163,
      entityCount: 2,
      eventCount: 1,
      publicationCount: 1,
      stepCount: 3,
      succeededSteps: 3,
    });
    expect(execution.data.outputs).toMatchObject({
      events: [
        {
          title: "Pitou",
        },
      ],
      poster: {
        status: "compiled",
      },
    });
    expect(execution.data.renderedLog).toContain("step run_vision succeeded in 5.916s");
    expect(execution.data.renderedLog).toContain("publication compiled/current from=copywriter_output");
  });
});
