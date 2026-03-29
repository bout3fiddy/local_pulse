import { SQL, type SQLOptions, type SQLInstance } from "bun";

import type { ProviderCommandOptions, ProviderExecution } from "../core/provider";
import type { ResolvedProfile, SslMode } from "../core/profile";
import { diagnostic, freshness, makeSection, type Diagnostic } from "../core/result";
import { bunCommandRunner, type CommandRunner } from "../core/runner";

type PostgresCommandName = "events" | "freshness" | "validate" | "workflow-log";

interface PostgresCandidate {
  key: string;
  serviceName: string | null;
  source: "env" | "railway-variable";
  url: string;
}

interface CandidateOutcome {
  candidate: PostgresCandidate;
  error: string | null;
  validation: ValidationState | null;
}

interface ValidationState {
  columns: {
    createdAt: boolean;
    description: boolean;
    eventDateTime: boolean;
    location: boolean;
    performers: boolean;
    posterId: boolean;
    pricing: boolean;
    title: boolean;
    updatedAt: boolean;
  };
  currentDatabase: string | null;
  currentSchema: string | null;
  currentUser: string | null;
  tables: Array<{ name: string; present: boolean }>;
  valid: boolean;
}

interface WorkflowLineageRow {
  absurd_task_id: string | null;
  branch_key: string | null;
  completed_at: Date | string | null;
  created_at: Date | string | null;
  lineage_id: string;
  poster_id: string;
  reason: string;
  status: string;
  target_spec_hash: string;
  target_spec_json: unknown;
}

interface WorkflowStepRow {
  artifact_id: string | null;
  error_code: string | null;
  error_message: string | null;
  finished_at: Date | string | null;
  metadata_json: unknown;
  source_kind: string | null;
  started_at: Date | string | null;
  status: string;
  step_key: string;
  workflow_subject_key: string | null;
}

interface WorkflowArtifactRow {
  artifact_id: string;
  artifact_kind: string;
  content_hash: string | null;
  created_at: Date | string | null;
  metadata_json: unknown;
  payload_json: unknown;
  quality_state: string | null;
  source_kind: string | null;
  workflow_subject_key: string | null;
}

interface WorkflowPublicationRow {
  created_at: Date | string | null;
  idempotency_key: string;
  milestone_key: string;
  payload_json: unknown;
  publication_id: string;
  selection_role: string;
  source_artifact_id: string;
}

interface WorkflowPosterRow {
  compiled_at: Date | string | null;
  created_at: Date | string | null;
  enriched_at: Date | string | null;
  poster_id: string;
  status: string | null;
  vision_status: string | null;
}

interface WorkflowEventRow {
  event_datetime: Date | string | null;
  genre_tags: unknown;
  location: string | null;
  performers: unknown;
  title: string;
  type_tags: unknown;
  vibe_tags: unknown;
}

interface WorkflowEntityRow {
  description: string | null;
  entity_type: string | null;
  name: string;
  workflow_subject_key: string | null;
}

interface WorkflowLogEntry {
  artifactId?: string | null;
  artifactKind?: string | null;
  durationSeconds?: number | null;
  errorCode?: string | null;
  kind: "lineage" | "publication" | "step";
  message: string;
  milestoneKey?: string;
  selectionRole?: string;
  sourceArtifactId?: string | null;
  sourceKind?: string | null;
  status?: string | null;
  stepKey?: string;
  timestamp: string | null;
}

interface PostgresTargetResolution {
  candidates: CandidateOutcome[];
  selected: CandidateOutcome | null;
}

interface SqlClientFactory {
  create(url: string, options: SQLOptions): SqlInstanceWithUnsafe;
}

type SqlInstanceWithUnsafe = SQLInstance & {
  unsafe<T = Record<string, unknown>>(sql: string, values?: unknown[]): Promise<T[]>;
};

const postgresSqlFactory: SqlClientFactory = {
  create(url, options) {
    return new SQL(url, options) as SqlInstanceWithUnsafe;
  },
};

function toRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

function asString(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.map((item) => String(item)) : [];
}

function asObject(value: unknown): Record<string, unknown> | null {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function asIsoTimestamp(value: unknown): string | null {
  if (!value) {
    return null;
  }

  if (value instanceof Date) {
    return value.toISOString();
  }

  if (typeof value === "string") {
    const parsed = new Date(value);
    return Number.isNaN(parsed.valueOf()) ? value : parsed.toISOString();
  }

  return null;
}

function durationSeconds(start: unknown, end: unknown): number | null {
  if (!start || !end) {
    return null;
  }

  const startDate = start instanceof Date ? start : new Date(String(start));
  const endDate = end instanceof Date ? end : new Date(String(end));
  if (Number.isNaN(startDate.valueOf()) || Number.isNaN(endDate.valueOf())) {
    return null;
  }

  return Math.max(0, (endDate.valueOf() - startDate.valueOf()) / 1000);
}

function summarizeWorkflowTarget(options: ProviderCommandOptions): {
  lineageId: string | null;
  mode: "latest" | "lineage" | "poster";
  posterId: string | null;
} {
  if (options.lineageId) {
    return {
      mode: "lineage",
      lineageId: options.lineageId,
      posterId: null,
    };
  }

  if (options.posterId) {
    return {
      mode: "poster",
      lineageId: null,
      posterId: options.posterId,
    };
  }

  return {
    mode: "latest",
    lineageId: null,
    posterId: null,
  };
}

function renderWorkflowLog(
  lineage: WorkflowLineageRow,
  summary: Record<string, unknown>,
  entries: WorkflowLogEntry[],
  outputs: {
    entities: WorkflowEntityRow[];
    events: WorkflowEventRow[];
    poster: WorkflowPosterRow | null;
  },
): string {
  const lines = [
    `lineage: ${lineage.lineage_id}`,
    `poster: ${lineage.poster_id}`,
    `status: ${lineage.status} reason=${lineage.reason} branch=${lineage.branch_key ?? "default"}`,
    `started: ${asIsoTimestamp(lineage.created_at) ?? "(unknown)"}`,
    `completed: ${asIsoTimestamp(lineage.completed_at) ?? "(in-flight)"}`,
    `duration_seconds: ${asNumber(summary.durationSeconds)?.toFixed(3) ?? "n/a"}`,
    `poster_status: ${outputs.poster?.status ?? "unknown"} steps=${summary.stepCount} artifacts=${summary.artifactCount} publications=${summary.publicationCount} events=${summary.eventCount} entities=${summary.entityCount}`,
    "",
    "timeline:",
    ...entries.map((entry) => `${entry.timestamp ?? "(unknown)"} ${entry.message}`),
  ];

  if (outputs.events.length > 0) {
    lines.push("", "events:");
    lines.push(
      ...outputs.events.map(
        (event) =>
          `${event.title} @ ${asIsoTimestamp(event.event_datetime) ?? "(unknown)"}${event.location ? ` :: ${event.location}` : ""}`,
      ),
    );
  }

  if (outputs.entities.length > 0) {
    lines.push("", "entities:");
    lines.push(
      ...outputs.entities.map(
        (entity) =>
          `${entity.name}${entity.entity_type ? ` (${entity.entity_type})` : ""}`,
      ),
    );
  }

  return `${lines.join("\n")}\n`;
}

function tableMatchesRelation(tableName: string, relation: string | null): boolean {
  if (!relation) {
    return false;
  }

  if (relation === tableName) {
    return true;
  }

  const unqualifiedTable = tableName.split(".").at(-1);
  return relation === unqualifiedTable;
}

function sslValueFor(url: string, sslMode: SslMode): SQLOptions["ssl"] {
  if (sslMode === "disable") {
    return false;
  }

  try {
    const parsed = new URL(url);
    if (parsed.searchParams.get("sslmode") === "disable") {
      return false;
    }
    if (parsed.hostname === "127.0.0.1" || parsed.hostname === "localhost") {
      return false;
    }
  } catch {
    return { rejectUnauthorized: sslMode !== "prefer" } as unknown as SQLOptions["ssl"];
  }

  // Bun's PostgreSQL client rejects string SSL modes against Railway's public proxy
  // ("tls must be a boolean or an object"), so encode non-disabled modes as TLS options.
  return { rejectUnauthorized: sslMode !== "prefer" } as unknown as SQLOptions["ssl"];
}

export function buildPostgresConnectionOptions(
  profile: ResolvedProfile,
  url: string,
): SQLOptions {
  return {
    connection: {
      application_name: profile.config.postgres.applicationName,
      options: "-c statement_timeout=5000 -c default_transaction_read_only=on",
    },
    connectionTimeout: profile.config.postgres.connectTimeoutSeconds,
    max: 1,
    prepare: true,
    ssl: sslValueFor(url, profile.config.postgres.sslMode),
  };
}

function normalizeRailwayVariables(payload: unknown): Record<string, string> {
  if (Array.isArray(payload)) {
    return Object.fromEntries(
      payload.flatMap((entry) => {
        const record = toRecord(entry);
        const key = asString(record.name) ?? asString(record.key);
        const value = record.value;
        if (!key || typeof value !== "string" || value.length === 0) {
          return [];
        }
        return [[key, value]];
      }),
    );
  }

  const record = toRecord(payload);
  return Object.fromEntries(
    Object.entries(record).flatMap(([key, value]) => {
      if (typeof value !== "string" || value.length === 0) {
        return [];
      }
      return [[key, value]];
    }),
  );
}

async function listRailwayVariables(
  runner: CommandRunner,
  serviceName: string,
  environment: string,
  timeoutSeconds: number,
): Promise<Record<string, string>> {
  const result = await runner.run({
    command: [
      "railway",
      "variable",
      "list",
      "--service",
      serviceName,
      "--environment",
      environment,
      "--json",
    ],
    timeoutMs: timeoutSeconds * 1_000,
  });

  if (result.timedOut) {
    throw new Error(`Railway variable list timed out for ${serviceName}`);
  }
  if ((result.exitCode ?? 1) !== 0) {
    throw new Error(result.stderr || `Railway variable list failed for ${serviceName}`);
  }

  return normalizeRailwayVariables(JSON.parse(result.stdout));
}

export async function discoverPostgresCandidates(
  profile: ResolvedProfile,
  runner: CommandRunner,
  timeoutSeconds: number,
): Promise<PostgresCandidate[]> {
  const seen = new Set<string>();
  const candidates: PostgresCandidate[] = [];
  const serviceOrder = [
    profile.config.postgres.bridgeServiceName,
    ...profile.config.railway.defaultServices,
  ];

  for (const serviceName of serviceOrder) {
    try {
      const variables = await listRailwayVariables(
        runner,
        serviceName,
        profile.config.railway.environmentName,
        timeoutSeconds,
      );
      for (const key of ["DATABASE_PUBLIC_URL", "DATABASE_URL"]) {
        const url = variables[key];
        if (!url || seen.has(url)) {
          continue;
        }
        seen.add(url);
        candidates.push({
          key,
          serviceName,
          source: "railway-variable",
          url,
        });
      }
    } catch {
      continue;
    }
  }

  const ambient = profile.resolvedEnv["postgres.databaseUrl"];
  if (ambient && !seen.has(ambient)) {
    candidates.push({
      key: "DATABASE_URL",
      serviceName: null,
      source: "env",
      url: ambient,
    });
  }

  return candidates;
}

function summarizeCandidate(candidate: PostgresCandidate) {
  try {
    const parsed = new URL(candidate.url);
    return {
      host: parsed.hostname,
      path: parsed.pathname,
      key: candidate.key,
      serviceName: candidate.serviceName,
      source: candidate.source,
    };
  } catch {
    return {
      host: "(invalid-url)",
      path: null,
      key: candidate.key,
      serviceName: candidate.serviceName,
      source: candidate.source,
    };
  }
}

async function validateCandidate(
  profile: ResolvedProfile,
  candidate: PostgresCandidate,
  sqlFactory: SqlClientFactory,
): Promise<CandidateOutcome> {
  const client = sqlFactory.create(candidate.url, buildPostgresConnectionOptions(profile, candidate.url));

  try {
    const reserved = await client.reserve();

    try {
      const [identity] = await reserved<{
        current_database: string | null;
        current_schema: string | null;
        current_user: string | null;
      }>`
        select
          current_database() as current_database,
          current_schema() as current_schema,
          current_user as current_user
      `;

      const tables = await Promise.all(
        profile.config.postgres.validationTables.map(async (tableName) => {
          const [row] = await reserved<{ relation: string | null }>`
            select to_regclass(${tableName})::text as relation
          `;

          return {
            name: tableName,
            present: tableMatchesRelation(tableName, row?.relation ?? null),
          };
        }),
      );

      const columnRows = await reserved<{ column_name: string }>`
        select column_name
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'events'
          and column_name in ('created_at', 'updated_at', 'event_datetime', 'poster_id', 'location', 'title', 'description', 'performers', 'pricing')
      `;

      const columns = new Set(columnRows.map((row) => row.column_name));
      const validation: ValidationState = {
        columns: {
          createdAt: columns.has("created_at"),
          description: columns.has("description"),
          eventDateTime: columns.has("event_datetime"),
          location: columns.has("location"),
          performers: columns.has("performers"),
          posterId: columns.has("poster_id"),
          pricing: columns.has("pricing"),
          title: columns.has("title"),
          updatedAt: columns.has("updated_at"),
        },
        currentDatabase: identity?.current_database ?? null,
        currentSchema: identity?.current_schema ?? null,
        currentUser: identity?.current_user ?? null,
        tables,
        valid: tables.every((table) => table.present),
      };

      return {
        candidate,
        error: null,
        validation,
      };
    } finally {
      reserved.release();
      await client.close({ timeout: 1 });
    }
  } catch (error) {
    try {
      await client.close({ timeout: 1 });
    } catch {
      // Best effort on a failed candidate.
    }

    return {
      candidate,
      error: error instanceof Error ? error.message : String(error),
      validation: null,
    };
  }
}

async function resolveTarget(
  profile: ResolvedProfile,
  runner: CommandRunner,
  sqlFactory: SqlClientFactory,
  timeoutSeconds: number,
): Promise<PostgresTargetResolution> {
  const candidates = await discoverPostgresCandidates(profile, runner, timeoutSeconds);
  const outcomes: CandidateOutcome[] = [];

  for (const candidate of candidates) {
    outcomes.push(await validateCandidate(profile, candidate, sqlFactory));
  }

  return {
    candidates: outcomes,
    selected: outcomes.find((outcome) => outcome.validation?.valid) ?? null,
  };
}

function buildTargetDiagnostics(resolution: PostgresTargetResolution): Diagnostic[] {
  const diagnostics: Diagnostic[] = [];

  for (const outcome of resolution.candidates) {
    if (outcome.error) {
      diagnostics.push(
        diagnostic(
          "POSTGRES_TARGET_UNREACHABLE",
          `Could not connect to ${outcome.candidate.source} candidate`,
          `${summarizeCandidate(outcome.candidate).host}: ${outcome.error}`,
        ),
      );
      continue;
    }

    if (outcome.validation && !outcome.validation.valid) {
      const missing = outcome.validation.tables.filter((table) => !table.present).map((table) => table.name);
      diagnostics.push(
        diagnostic(
          "POSTGRES_TARGET_INVALID",
          `Connected candidate is missing Local Pulse tables`,
          `${summarizeCandidate(outcome.candidate).host}: ${missing.join(", ")}`,
        ),
      );
    }
  }

  if (resolution.candidates.length === 0) {
    diagnostics.push(
      diagnostic("POSTGRES_NO_CANDIDATES", "No Postgres URL candidates were discoverable from Railway or env"),
    );
  }

  return diagnostics;
}

async function withSelectedClient<T>(
  profile: ResolvedProfile,
  selected: CandidateOutcome,
  sqlFactory: SqlClientFactory,
  fn: (client: SqlInstanceWithUnsafe) => Promise<T>,
): Promise<T> {
  const client = sqlFactory.create(
    selected.candidate.url,
    buildPostgresConnectionOptions(profile, selected.candidate.url),
  );

  try {
    return await fn(client);
  } finally {
    await client.close({ timeout: 1 });
  }
}

async function executeValidate(
  options: ProviderCommandOptions,
  runner: CommandRunner,
  sqlFactory: SqlClientFactory,
): Promise<ProviderExecution> {
  const resolution = await resolveTarget(options.profile, runner, sqlFactory, options.timeoutSeconds);
  const warnings = buildTargetDiagnostics(resolution);
  const selected = resolution.selected;

  const section = makeSection({
    id: "postgres-validate",
    title: "Postgres validation",
    status: selected ? (warnings.length > 0 ? "partial" : "ok") : "unavailable",
    source: selected ? "postgres-direct" : "railway-db-bridge",
    backend: "bun-sql",
    summary: selected
      ? `Validated Local Pulse tables on ${summarizeCandidate(selected.candidate).host}.`
      : "No valid Local Pulse Postgres target was found.",
    freshness: freshness(
      selected ? "fresh" : "unavailable",
      selected
        ? "Target validation ran against live Postgres metadata and Local Pulse tables."
        : "No valid Postgres target was available for validation.",
      {
        observedAt: options.now?.toISOString() ?? new Date().toISOString(),
        maxAgeSeconds: selected ? 60 : null,
      },
    ),
    warnings,
    errors: [],
    data: {
      candidates: resolution.candidates.map((outcome) => ({
        candidate: summarizeCandidate(outcome.candidate),
        error: outcome.error,
        validation: outcome.validation,
      })),
      connectionOptions: {
        applicationName: options.profile.config.postgres.applicationName,
        connectTimeoutSeconds: options.profile.config.postgres.connectTimeoutSeconds,
        sslMode: options.profile.config.postgres.sslMode,
      },
      selected:
        selected === null
          ? null
          : {
              candidate: summarizeCandidate(selected.candidate),
              validation: selected.validation,
            },
    },
  });

  return {
    section,
    summary: section.summary,
    data: section.data as Record<string, unknown>,
    warnings,
    freshness: section.freshness,
  };
}

async function executeFreshness(
  options: ProviderCommandOptions,
  runner: CommandRunner,
  sqlFactory: SqlClientFactory,
): Promise<ProviderExecution> {
  const resolution = await resolveTarget(options.profile, runner, sqlFactory, options.timeoutSeconds);
  const warnings = buildTargetDiagnostics(resolution);
  const selected = resolution.selected;

  if (!selected || !selected.validation) {
    const section = makeSection({
      id: "postgres-freshness",
      title: "Postgres freshness",
      status: "unavailable",
      source: "railway-db-bridge",
      backend: "bun-sql",
      summary: "Postgres freshness is unavailable because no valid Local Pulse target was resolved.",
      freshness: freshness("unavailable", "Freshness checks require a validated Local Pulse target."),
      warnings,
      errors: [],
      data: {
        selected: null,
      },
    });

    return {
      section,
      summary: section.summary,
      data: section.data as Record<string, unknown>,
      warnings,
      freshness: section.freshness,
    };
  }

  const selectedValidation = selected.validation!;
  const stats = await withSelectedClient(options.profile, selected, sqlFactory, async (client) => {
    let row:
      | {
          max_created_at: string | null;
          max_event_datetime: string | null;
          max_updated_at: string | null;
        }
      | undefined;

    if (selectedValidation.columns.createdAt && selectedValidation.columns.updatedAt && selectedValidation.columns.eventDateTime) {
      [row] = await client<{
        max_created_at: string | null;
        max_event_datetime: string | null;
        max_updated_at: string | null;
      }>`
        select
          max(created_at) as max_created_at,
          max(updated_at) as max_updated_at,
          max(event_datetime) as max_event_datetime
        from events
      `;
    } else if (selectedValidation.columns.createdAt && selectedValidation.columns.updatedAt) {
      [row] = await client<{
        max_created_at: string | null;
        max_event_datetime: string | null;
        max_updated_at: string | null;
      }>`
        select
          max(created_at) as max_created_at,
          max(updated_at) as max_updated_at,
          null as max_event_datetime
        from events
      `;
    } else if (selectedValidation.columns.createdAt && selectedValidation.columns.eventDateTime) {
      [row] = await client<{
        max_created_at: string | null;
        max_event_datetime: string | null;
        max_updated_at: string | null;
      }>`
        select
          max(created_at) as max_created_at,
          null as max_updated_at,
          max(event_datetime) as max_event_datetime
        from events
      `;
    } else if (selectedValidation.columns.updatedAt && selectedValidation.columns.eventDateTime) {
      [row] = await client<{
        max_created_at: string | null;
        max_event_datetime: string | null;
        max_updated_at: string | null;
      }>`
        select
          null as max_created_at,
          max(updated_at) as max_updated_at,
          max(event_datetime) as max_event_datetime
        from events
      `;
    } else if (selectedValidation.columns.createdAt) {
      [row] = await client<{
        max_created_at: string | null;
        max_event_datetime: string | null;
        max_updated_at: string | null;
      }>`
        select
          max(created_at) as max_created_at,
          null as max_updated_at,
          null as max_event_datetime
        from events
      `;
    } else if (selectedValidation.columns.updatedAt) {
      [row] = await client<{
        max_created_at: string | null;
        max_event_datetime: string | null;
        max_updated_at: string | null;
      }>`
        select
          null as max_created_at,
          max(updated_at) as max_updated_at,
          null as max_event_datetime
        from events
      `;
    } else if (selectedValidation.columns.eventDateTime) {
      [row] = await client<{
        max_created_at: string | null;
        max_event_datetime: string | null;
        max_updated_at: string | null;
      }>`
        select
          null as max_created_at,
          null as max_updated_at,
          max(event_datetime) as max_event_datetime
        from events
      `;
    }

    return row ?? {
      max_created_at: null,
      max_event_datetime: null,
      max_updated_at: null,
    };
  });

  const freshnessWarnings = [...warnings];
  if (!selectedValidation.columns.createdAt || !selectedValidation.columns.updatedAt) {
    freshnessWarnings.push(
      diagnostic(
        "POSTGRES_AUDIT_COLUMNS_MISSING",
        "events.created_at or events.updated_at is missing; recent write activity is only partially available",
      ),
    );
  }

  const section = makeSection({
    id: "postgres-freshness",
    title: "Postgres freshness",
    status: freshnessWarnings.length > 0 ? "partial" : "ok",
    source: "postgres-direct",
    backend: "bun-sql",
    summary: `Freshness check ran against ${summarizeCandidate(selected.candidate).host}.`,
    freshness: freshness("fresh", "Freshness is based on live event-table timestamps.", {
      observedAt: options.now?.toISOString() ?? new Date().toISOString(),
      maxAgeSeconds: 60,
    }),
    warnings: freshnessWarnings,
    errors: [],
    data: {
      selected: summarizeCandidate(selected.candidate),
      timestamps: stats,
      validation: selectedValidation,
    },
  });

  return {
    section,
    summary: section.summary,
    data: section.data as Record<string, unknown>,
    warnings: freshnessWarnings,
    freshness: section.freshness,
  };
}

async function executeEvents(
  options: ProviderCommandOptions,
  runner: CommandRunner,
  sqlFactory: SqlClientFactory,
): Promise<ProviderExecution> {
  const resolution = await resolveTarget(options.profile, runner, sqlFactory, options.timeoutSeconds);
  const warnings = buildTargetDiagnostics(resolution);
  const selected = resolution.selected;

  if (!selected || !selected.validation) {
    const section = makeSection({
      id: "postgres-events",
      title: "Postgres events",
      status: "unavailable",
      source: "railway-db-bridge",
      backend: "bun-sql",
      summary: "Event inventory is unavailable because no valid Local Pulse target was resolved.",
      freshness: freshness("unavailable", "Event inventory requires a validated Local Pulse target."),
      warnings,
      errors: [],
      data: {
        selected: null,
      },
    });

    return {
      section,
      summary: section.summary,
      data: section.data as Record<string, unknown>,
      warnings,
      freshness: section.freshness,
    };
  }

  const selectedValidation = selected.validation!;
  const data = await withSelectedClient(options.profile, selected, sqlFactory, async (client) => {
    const [inventory] = await client<{
      posters_with_events: number;
      total_events: number;
      upcoming_events: number;
    }>`
      select
        count(*)::int as total_events,
        count(*) filter (where event_datetime >= now())::int as upcoming_events,
        count(distinct poster_id)::int as posters_with_events
      from events
    `;

    let recentActivity:
      | {
          created_last_24h: number;
          max_created_at: string | null;
          max_updated_at: string | null;
          updated_last_24h: number;
        }
      | undefined;

    if (selectedValidation.columns.createdAt && selectedValidation.columns.updatedAt) {
      [recentActivity] = await client<{
        created_last_24h: number;
        max_created_at: string | null;
        max_updated_at: string | null;
        updated_last_24h: number;
      }>`
        select
          count(*) filter (where created_at >= now() - interval '24 hours')::int as created_last_24h,
          count(*) filter (where updated_at >= now() - interval '24 hours')::int as updated_last_24h,
          max(created_at) as max_created_at,
          max(updated_at) as max_updated_at
        from events
      `;
    } else if (selectedValidation.columns.createdAt) {
      [recentActivity] = await client<{
        created_last_24h: number;
        max_created_at: string | null;
        max_updated_at: string | null;
        updated_last_24h: number;
      }>`
        select
          count(*) filter (where created_at >= now() - interval '24 hours')::int as created_last_24h,
          0::int as updated_last_24h,
          max(created_at) as max_created_at,
          null as max_updated_at
        from events
      `;
    } else if (selectedValidation.columns.updatedAt) {
      [recentActivity] = await client<{
        created_last_24h: number;
        max_created_at: string | null;
        max_updated_at: string | null;
        updated_last_24h: number;
      }>`
        select
          0::int as created_last_24h,
          count(*) filter (where updated_at >= now() - interval '24 hours')::int as updated_last_24h,
          null as max_created_at,
          max(updated_at) as max_updated_at
        from events
      `;
    }

    const locations = selectedValidation.columns.location
      ? await client<{ location: string; upcoming_events: number }>`
          select
            coalesce(location, '(unknown)') as location,
            count(*) filter (where event_datetime >= now())::int as upcoming_events
          from events
          group by 1
          order by upcoming_events desc, location asc
          limit 10
        `
      : [];

    let coverage:
      | {
          total_events: number;
          with_description: number;
          with_location: number;
          with_performers: number;
          with_pricing: number;
          with_title: number;
        }
      | undefined;

    if (
      selectedValidation.columns.title &&
      selectedValidation.columns.description &&
      selectedValidation.columns.location &&
      selectedValidation.columns.performers &&
      selectedValidation.columns.pricing
    ) {
      [coverage] = await client<{
        total_events: number;
        with_description: number;
        with_location: number;
        with_performers: number;
        with_pricing: number;
        with_title: number;
      }>`
        select
          count(*)::int as total_events,
          count(*) filter (where title is not null and btrim(title) <> '')::int as with_title,
          count(*) filter (where description is not null and btrim(description) <> '')::int as with_description,
          count(*) filter (where location is not null and btrim(location) <> '')::int as with_location,
          count(*) filter (where performers is not null)::int as with_performers,
          count(*) filter (where pricing is not null)::int as with_pricing
        from events
      `;
    }

    return {
      coverage: coverage ?? {
        total_events: inventory?.total_events ?? 0,
        with_description: 0,
        with_location: 0,
        with_performers: 0,
        with_pricing: 0,
        with_title: 0,
      },
      inventory: inventory ?? {
        posters_with_events: 0,
        total_events: 0,
        upcoming_events: 0,
      },
      locations,
      recentActivity: recentActivity ?? {
        created_last_24h: 0,
        max_created_at: null,
        max_updated_at: null,
        updated_last_24h: 0,
      },
    };
  });

  const eventWarnings = [...warnings];
  if (!selectedValidation.columns.createdAt || !selectedValidation.columns.updatedAt) {
    eventWarnings.push(
      diagnostic(
        "POSTGRES_EVENT_AUDIT_PARTIAL",
        "Recent event create/update activity is partial because audit columns are missing",
      ),
    );
  }

  const section = makeSection({
    id: "postgres-events",
    title: "Postgres events",
    status: eventWarnings.length > 0 ? "partial" : "ok",
    source: "postgres-direct",
    backend: "bun-sql",
    summary: `${data.inventory.total_events} total events and ${data.inventory.upcoming_events} upcoming events from the validated Local Pulse database.`,
    freshness: freshness("fresh", "Event inventory is read directly from the live events table.", {
      observedAt: options.now?.toISOString() ?? new Date().toISOString(),
      maxAgeSeconds: 60,
    }),
    warnings: eventWarnings,
    errors: [],
    data: {
      selected: summarizeCandidate(selected.candidate),
      validation: selectedValidation,
      ...data,
    },
  });

  return {
    section,
    summary: section.summary,
    data: section.data as Record<string, unknown>,
    warnings: eventWarnings,
    freshness: section.freshness,
  };
}

async function executeWorkflowLog(
  options: ProviderCommandOptions,
  runner: CommandRunner,
  sqlFactory: SqlClientFactory,
): Promise<ProviderExecution> {
  const resolution = await resolveTarget(options.profile, runner, sqlFactory, options.timeoutSeconds);
  const warnings = buildTargetDiagnostics(resolution);
  const selected = resolution.selected;
  const target = summarizeWorkflowTarget(options);

  if (!selected || !selected.validation) {
    const section = makeSection({
      id: "postgres-workflow-log",
      title: "Postgres workflow log",
      status: "unavailable",
      source: "railway-db-bridge",
      backend: "bun-sql",
      summary: "Workflow log lookup is unavailable because no valid Local Pulse target was resolved.",
      freshness: freshness("unavailable", "Workflow log lookups require a validated Local Pulse target."),
      warnings,
      errors: [],
      data: {
        selected: null,
        target,
      },
    });

    return {
      section,
      summary: section.summary,
      data: section.data as Record<string, unknown>,
      warnings,
      freshness: section.freshness,
    };
  }

  try {
    const data = await withSelectedClient(options.profile, selected, sqlFactory, async (client) => {
      let lineage: WorkflowLineageRow | undefined;

      if (options.lineageId) {
        [lineage] = await client<WorkflowLineageRow>`
          select
            lineage_id,
            poster_id,
            branch_key,
            reason,
            status,
            absurd_task_id,
            target_spec_hash,
            target_spec_json,
            created_at,
            completed_at
          from enrichment_lineages
          where lineage_id = ${options.lineageId}
          limit 1
        `;
      } else if (options.posterId) {
        [lineage] = await client<WorkflowLineageRow>`
          select
            lineage_id,
            poster_id,
            branch_key,
            reason,
            status,
            absurd_task_id,
            target_spec_hash,
            target_spec_json,
            created_at,
            completed_at
          from enrichment_lineages
          where poster_id = ${options.posterId}
          order by created_at desc
          limit 1
        `;
      } else if (options.window) {
        [lineage] = await client<WorkflowLineageRow>`
          select
            lineage_id,
            poster_id,
            branch_key,
            reason,
            status,
            absurd_task_id,
            target_spec_hash,
            target_spec_json,
            created_at,
            completed_at
          from enrichment_lineages
          where created_at >= ${options.window.start.toISOString()}
            and created_at < ${options.window.end.toISOString()}
          order by created_at desc
          limit 1
        `;
      } else {
        [lineage] = await client<WorkflowLineageRow>`
          select
            lineage_id,
            poster_id,
            branch_key,
            reason,
            status,
            absurd_task_id,
            target_spec_hash,
            target_spec_json,
            created_at,
            completed_at
          from enrichment_lineages
          order by created_at desc
          limit 1
        `;
      }

      if (!lineage) {
        return null;
      }

      const [steps, artifacts, publications, posterRows, events, entities] = await Promise.all([
        client<WorkflowStepRow>`
          select
            step_key,
            subject_key as workflow_subject_key,
            status,
            source_kind,
            artifact_id,
            error_code,
            error_message,
            metadata_json,
            started_at,
            finished_at
          from enrichment_step_attempts
          where lineage_id = ${lineage.lineage_id}
          order by started_at asc, attempt_id asc
        `,
        client<WorkflowArtifactRow>`
          select
            artifact_id,
            artifact_kind,
            subject_key as workflow_subject_key,
            quality_state,
            source_kind,
            content_hash,
            payload_json,
            metadata_json,
            created_at
          from enrichment_artifacts
          where producer_lineage_id = ${lineage.lineage_id}
          order by created_at asc, artifact_id asc
        `,
        client<WorkflowPublicationRow>`
          select
            publication_id,
            milestone_key,
            selection_role,
            source_artifact_id,
            idempotency_key,
            payload_json,
            created_at
          from enrichment_publications
          where lineage_id = ${lineage.lineage_id}
          order by created_at asc, publication_id asc
        `,
        client<WorkflowPosterRow>`
          select
            poster_id,
            status,
            vision_status,
            created_at,
            compiled_at,
            enriched_at
          from posters
          where poster_id = ${lineage.poster_id}
          limit 1
        `,
        client<WorkflowEventRow>`
          select
            title,
            event_datetime,
            location,
            performers,
            genre_tags,
            vibe_tags,
            type_tags
          from events
          where poster_id = ${lineage.poster_id}
          order by event_id asc
        `,
        client<WorkflowEntityRow>`
          select
            workflow_subject_key,
            name,
            entity_type,
            description
          from entities
          where poster_id = ${lineage.poster_id}
          order by workflow_subject_key asc nulls last, name asc
        `,
      ]);
      const poster = posterRows[0];

      const artifactById = new Map(artifacts.map((artifact) => [artifact.artifact_id, artifact]));
      const entries: WorkflowLogEntry[] = [
        {
          kind: "lineage",
          message: `lineage started reason=${lineage.reason} status=${lineage.status} branch=${lineage.branch_key ?? "default"}`,
          status: lineage.status,
          timestamp: asIsoTimestamp(lineage.created_at),
        },
        ...steps.map((step) => {
          const artifact = step.artifact_id ? artifactById.get(step.artifact_id) : undefined;
          const stepDuration = durationSeconds(step.started_at, step.finished_at);
          const statusBits = [
            `step ${step.step_key}`,
            step.status,
            stepDuration === null ? null : `in ${stepDuration.toFixed(3)}s`,
            step.source_kind ? `source=${step.source_kind}` : null,
            artifact?.artifact_kind ? `artifact=${artifact.artifact_kind}` : null,
            step.error_code ? `error=${step.error_code}` : null,
          ].filter(Boolean);

          return {
            artifactId: step.artifact_id,
            artifactKind: artifact?.artifact_kind ?? null,
            durationSeconds: stepDuration,
            errorCode: step.error_code,
            kind: "step",
            message: statusBits.join(" "),
            sourceKind: step.source_kind,
            status: step.status,
            stepKey: step.step_key,
            timestamp: asIsoTimestamp(step.finished_at ?? step.started_at),
          } satisfies WorkflowLogEntry;
        }),
        ...publications.map((publication) => {
          const artifact = artifactById.get(publication.source_artifact_id);
          return {
            kind: "publication",
            message: `publication ${publication.milestone_key}/${publication.selection_role}${artifact?.artifact_kind ? ` from=${artifact.artifact_kind}` : ""}`,
            milestoneKey: publication.milestone_key,
            selectionRole: publication.selection_role,
            sourceArtifactId: publication.source_artifact_id,
            timestamp: asIsoTimestamp(publication.created_at),
          } satisfies WorkflowLogEntry;
        }),
      ];

      if (lineage.completed_at) {
        entries.push({
          durationSeconds: durationSeconds(lineage.created_at, lineage.completed_at),
          kind: "lineage",
          message: `lineage ${lineage.status} in ${durationSeconds(lineage.created_at, lineage.completed_at)?.toFixed(3) ?? "n/a"}s`,
          status: lineage.status,
          timestamp: asIsoTimestamp(lineage.completed_at),
        });
      }

      entries.sort((left, right) => (left.timestamp ?? "").localeCompare(right.timestamp ?? ""));

      const outputs = {
        poster: poster
          ? {
              ...poster,
              compiled_at: asIsoTimestamp(poster.compiled_at),
              created_at: asIsoTimestamp(poster.created_at),
              enriched_at: asIsoTimestamp(poster.enriched_at),
            }
          : null,
        events: events.map((event) => ({
          ...event,
          event_datetime: asIsoTimestamp(event.event_datetime),
          genre_tags: asStringArray(event.genre_tags),
          performers: asStringArray(event.performers),
          type_tags: asStringArray(event.type_tags),
          vibe_tags: asStringArray(event.vibe_tags),
        })),
        entities,
      };

      const summary = {
        artifactCount: artifacts.length,
        durationSeconds: durationSeconds(lineage.created_at, lineage.completed_at),
        entityCount: entities.length,
        eventCount: events.length,
        failedSteps: steps.filter((step) => step.status === "failed").length,
        posterStatus: poster?.status ?? null,
        publicationCount: publications.length,
        reusedSteps: steps.filter((step) => step.status === "reused").length,
        stepCount: steps.length,
        succeededSteps: steps.filter((step) => step.status === "succeeded").length,
      };

      const data: Record<string, unknown> = {
        entries,
        lineage: {
          ...lineage,
          completed_at: asIsoTimestamp(lineage.completed_at),
          created_at: asIsoTimestamp(lineage.created_at),
          target_spec_json:
            options.depth === "deep" ? asObject(lineage.target_spec_json) ?? lineage.target_spec_json : undefined,
        },
        outputs,
        renderedLog: renderWorkflowLog(lineage, summary, entries, {
          entities,
          events: outputs.events as WorkflowEventRow[],
          poster: outputs.poster as WorkflowPosterRow | null,
        }),
        selected: summarizeCandidate(selected.candidate),
        summary,
        target,
      };

      if (options.depth !== "summary") {
        data.artifacts = artifacts.map((artifact) => ({
          artifact_id: artifact.artifact_id,
          artifact_kind: artifact.artifact_kind,
          content_hash: artifact.content_hash,
          created_at: asIsoTimestamp(artifact.created_at),
          quality_state: artifact.quality_state,
          source_kind: artifact.source_kind,
          workflow_subject_key: artifact.workflow_subject_key,
        }));
        data.publications = publications.map((publication) => ({
          created_at: asIsoTimestamp(publication.created_at),
          idempotency_key: publication.idempotency_key,
          milestone_key: publication.milestone_key,
          selection_role: publication.selection_role,
          source_artifact_id: publication.source_artifact_id,
        }));
      }

      if (options.depth === "deep") {
        data.raw = {
          artifacts: artifacts.map((artifact) => ({
            ...artifact,
            created_at: asIsoTimestamp(artifact.created_at),
            metadata_json: asObject(artifact.metadata_json) ?? artifact.metadata_json,
            payload_json: asObject(artifact.payload_json) ?? artifact.payload_json,
          })),
          publications: publications.map((publication) => ({
            ...publication,
            created_at: asIsoTimestamp(publication.created_at),
            payload_json: asObject(publication.payload_json) ?? publication.payload_json,
          })),
          steps: steps.map((step) => ({
            ...step,
            finished_at: asIsoTimestamp(step.finished_at),
            metadata_json: asObject(step.metadata_json) ?? step.metadata_json,
            started_at: asIsoTimestamp(step.started_at),
          })),
        };
      }

      return data;
    });

    if (!data) {
      const notFoundWarnings = [
        ...warnings,
        diagnostic(
          "WORKFLOW_LOG_NOT_FOUND",
          "No durable enrichment lineage matched the requested workflow log target.",
        ),
      ];
      const section = makeSection({
        id: "postgres-workflow-log",
        title: "Postgres workflow log",
        status: "unavailable",
        source: "postgres-direct",
        backend: "bun-sql",
        summary: "No durable enrichment lineage matched the requested workflow log target.",
        freshness: freshness("unavailable", "No matching durable workflow lineage was found."),
        warnings: notFoundWarnings,
        errors: [],
        data: {
          selected: summarizeCandidate(selected.candidate),
          target,
        },
      });

      return {
        section,
        summary: section.summary,
        data: section.data as Record<string, unknown>,
        warnings: notFoundWarnings,
        freshness: section.freshness,
      };
    }

    const lineageData = asObject(data.lineage);
    const summaryData = asObject(data.summary);
    const section = makeSection({
      id: "postgres-workflow-log",
      title: "Postgres workflow log",
      status: warnings.length > 0 ? "partial" : "ok",
      source: "postgres-direct",
      backend: "bun-sql",
      summary: `Workflow log for lineage ${lineageData?.lineage_id ?? "(unknown)"} reconstructed from durable enrichment tables.`,
      freshness: freshness("fresh", "Workflow log is reconstructed directly from live durable workflow state.", {
        observedAt: options.now?.toISOString() ?? new Date().toISOString(),
        maxAgeSeconds: 60,
      }),
      warnings,
      errors: [],
      data,
    });

    return {
      section,
      summary:
        summaryData && typeof summaryData.durationSeconds === "number"
          ? `${section.summary} Duration ${summaryData.durationSeconds.toFixed(3)}s.`
          : section.summary,
      data: section.data as Record<string, unknown>,
      warnings,
      freshness: section.freshness,
    };
  } catch (error) {
    const workflowWarnings = [
      ...warnings,
      diagnostic(
        "POSTGRES_WORKFLOW_LOG_QUERY_FAILED",
        "Workflow log reconstruction failed against the selected Postgres target.",
        error instanceof Error ? error.message : String(error),
      ),
    ];
    const section = makeSection({
      id: "postgres-workflow-log",
      title: "Postgres workflow log",
      status: "unavailable",
      source: "postgres-direct",
      backend: "bun-sql",
      summary: "Workflow log reconstruction failed against the selected Postgres target.",
      freshness: freshness("unavailable", "Workflow log reconstruction did not complete successfully."),
      warnings: workflowWarnings,
      errors: [],
      data: {
        selected: summarizeCandidate(selected.candidate),
        target,
      },
    });

    return {
      section,
      summary: section.summary,
      data: section.data as Record<string, unknown>,
      warnings: workflowWarnings,
      freshness: section.freshness,
    };
  }
}

export async function executePostgresCommand(
  command: PostgresCommandName,
  options: ProviderCommandOptions,
  dependencies: {
    runner?: CommandRunner;
    sqlFactory?: SqlClientFactory;
  } = {},
): Promise<ProviderExecution> {
  const runner = dependencies.runner ?? options.runner ?? bunCommandRunner;
  const sqlFactory = dependencies.sqlFactory ?? postgresSqlFactory;

  switch (command) {
    case "validate":
      return executeValidate(options, runner, sqlFactory);
    case "freshness":
      return executeFreshness(options, runner, sqlFactory);
    case "events":
      return executeEvents(options, runner, sqlFactory);
    case "workflow-log":
      return executeWorkflowLog(options, runner, sqlFactory);
  }
}
