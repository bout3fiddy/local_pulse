import { SQL, type SQLOptions, type SQLInstance } from "bun";

import type { ProviderCommandOptions, ProviderExecution } from "../core/provider";
import type { ResolvedProfile, SslMode } from "../core/profile";
import { diagnostic, freshness, makeSection, type Diagnostic } from "../core/result";
import { bunCommandRunner, type CommandRunner } from "../core/runner";

type PostgresCommandName = "events" | "freshness" | "validate";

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
  }
}
