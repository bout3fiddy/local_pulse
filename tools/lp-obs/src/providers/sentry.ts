import type { ProviderCommandOptions, ProviderExecution } from "../core/provider";
import type { ResolvedProfile } from "../core/profile";
import { diagnostic, freshness, makeSection, type Diagnostic } from "../core/result";
import { bunCommandRunner, type CommandRunner } from "../core/runner";

type SentryCommandName = "counts" | "issues" | "tags" | "releases";

interface SentryEnv {
  apiBaseUrl: string;
  apiToken: string | null;
  orgSlug: string | null;
  projectSlug: string | null;
}

interface SentryProjectMeta {
  id: string;
  name: string;
  platform: string | null;
  slug: string;
}

interface SentryIssue {
  count: number;
  firstSeen: string | null;
  id: string;
  lastSeen: string | null;
  level: string | null;
  permalink: string | null;
  shortId: string;
  status: string;
  title: string;
  userCount: number;
}

interface SentryRelease {
  dateCreated: string | null;
  deployCount: number;
  id: number;
  lastDeploy: string | null;
  newGroups: number;
  version: string;
}

interface SentryCliInfo {
  defaultOrganization: string | null;
  defaultProject: string | null;
  method: string | null;
  scopes: string[];
  server: string | null;
  user: string | null;
}

function toRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

function asString(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

function asNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }
  if (typeof value === "string" && value.length > 0) {
    const numeric = Number(value);
    return Number.isFinite(numeric) ? numeric : null;
  }
  return null;
}

function getSentryEnv(profile: ResolvedProfile): { diagnostics: Diagnostic[]; env: SentryEnv } {
  const env: SentryEnv = {
    apiBaseUrl: profile.resolvedEnv["sentry.apiBaseUrl"] ?? profile.config.sentry.fallbackApiBaseUrl,
    apiToken: profile.resolvedEnv["sentry.apiToken"] ?? null,
    orgSlug: profile.resolvedEnv["sentry.orgSlug"] ?? null,
    projectSlug: profile.resolvedEnv["sentry.projectSlug"] ?? null,
  };

  const diagnostics: Diagnostic[] = [];
  if (!env.apiToken) {
    diagnostics.push(diagnostic("SENTRY_TOKEN_MISSING", "sentry.apiToken is not available in the current shell."));
  }
  if (!env.orgSlug) {
    diagnostics.push(diagnostic("SENTRY_ORG_MISSING", "sentry.orgSlug is not available in the current shell."));
  }
  if (!env.projectSlug) {
    diagnostics.push(diagnostic("SENTRY_PROJECT_MISSING", "sentry.projectSlug is not available in the current shell."));
  }

  return { diagnostics, env };
}

function defaultWindow(now: Date) {
  return {
    start: new Date(now.getTime() - 24 * 60 * 60 * 1000),
    end: now,
  };
}

function unixSeconds(date: Date): number {
  return Math.floor(date.getTime() / 1_000);
}

function resolutionForWindow(start: Date, end: Date): string {
  const seconds = Math.max(1, Math.floor((end.getTime() - start.getTime()) / 1_000));
  if (seconds <= 24 * 60 * 60) {
    return "1h";
  }
  if (seconds <= 7 * 24 * 60 * 60) {
    return "6h";
  }
  return "1d";
}

function normalizeSentryApiError(status: number, payload: unknown, headers: Headers): Diagnostic {
  const detail = asString(toRecord(payload).detail) ?? JSON.stringify(payload);
  if (status === 401) {
    return diagnostic("SENTRY_AUTH_FAILED", "Sentry API rejected the auth token.", detail);
  }
  if (status === 403) {
    return diagnostic("SENTRY_SCOPE_FAILED", "Sentry API token is missing the scope required for this endpoint.", detail);
  }
  if (status === 429 || headers.get("x-sentry-rate-limits")) {
    return diagnostic(
      "SENTRY_RATE_LIMIT",
      "Sentry API rate limit has been reached.",
      headers.get("x-sentry-rate-limits") ?? detail,
    );
  }
  return diagnostic("SENTRY_API_FAILED", `Sentry API request failed with HTTP ${status}.`, detail);
}

async function sentryRequest<TData>(
  env: SentryEnv,
  path: string,
  timeoutSeconds: number,
  fetchImpl: typeof fetch,
): Promise<{ data: TData | null; diagnostics: Diagnostic[] }> {
  if (!env.apiToken || !env.orgSlug || !env.projectSlug) {
    return { data: null, diagnostics: [] };
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutSeconds * 1_000);

  try {
    const response = await fetchImpl(`${env.apiBaseUrl}${path}`, {
      headers: {
        Authorization: `Bearer ${env.apiToken}`,
      },
      signal: controller.signal,
    });

    const payload = (await response.json().catch(() => null)) as unknown;
    if (!response.ok) {
      return {
        data: null,
        diagnostics: [normalizeSentryApiError(response.status, payload, response.headers)],
      };
    }

    return {
      data: payload as TData,
      diagnostics: [],
    };
  } catch (error) {
    return {
      data: null,
      diagnostics: [
        diagnostic(
          "SENTRY_TRANSPORT_FAILED",
          "Sentry API request failed before the server returned a response.",
          error instanceof Error ? error.message : String(error),
        ),
      ],
    };
  } finally {
    clearTimeout(timeout);
  }
}

function normalizeProjectMeta(payload: unknown): SentryProjectMeta | null {
  const record = toRecord(payload);
  const id = asString(record.id);
  const slug = asString(record.slug);
  const name = asString(record.name);

  if (!id || !slug || !name) {
    return null;
  }

  return {
    id,
    name,
    platform: asString(record.platform),
    slug,
  };
}

function normalizeIssues(payload: unknown): SentryIssue[] {
  if (!Array.isArray(payload)) {
    return [];
  }

  return payload.map((entry) => {
    const record = toRecord(entry);
    return {
      count: asNumber(record.count) ?? 0,
      firstSeen: asString(record.firstSeen),
      id: asString(record.id) ?? "(unknown)",
      lastSeen: asString(record.lastSeen),
      level: asString(record.level),
      permalink: asString(record.permalink),
      shortId: asString(record.shortId) ?? "(unknown)",
      status: asString(record.status) ?? "unknown",
      title: asString(record.title) ?? "(untitled issue)",
      userCount: asNumber(record.userCount) ?? 0,
    };
  });
}

function normalizeStats(payload: unknown) {
  if (!Array.isArray(payload)) {
    return [];
  }

  return payload
    .map((entry) => (Array.isArray(entry) ? entry : []))
    .filter((entry): entry is [number, number] => entry.length >= 2 && typeof entry[0] === "number" && typeof entry[1] === "number")
    .map(([timestamp, value]) => ({
      timestamp,
      value,
    }));
}

function normalizeTagValues(payload: unknown) {
  if (!Array.isArray(payload)) {
    return [];
  }

  return payload.map((entry) => {
    const record = toRecord(entry);
    return {
      count: asNumber(record.count) ?? 0,
      firstSeen: asString(record.firstSeen),
      key: asString(record.key) ?? "(unknown)",
      lastSeen: asString(record.lastSeen),
      value: asString(record.value) ?? asString(record.name) ?? "(unknown)",
    };
  });
}

function normalizeReleases(payload: unknown): SentryRelease[] {
  if (!Array.isArray(payload)) {
    return [];
  }

  return payload.map((entry) => {
    const record = toRecord(entry);
    return {
      dateCreated: asString(record.dateCreated),
      deployCount: asNumber(record.deployCount) ?? 0,
      id: asNumber(record.id) ?? 0,
      lastDeploy: asString(toRecord(record.lastDeploy).dateCreated) ?? asString(record.lastDeploy),
      newGroups: asNumber(record.newGroups) ?? 0,
      version: asString(record.version) ?? "(unknown)",
    };
  });
}

function parseCliInfo(output: string): SentryCliInfo {
  const lines = output.split(/\r?\n/);
  const scopes = lines
    .filter((line) => line.trim().startsWith("- "))
    .map((line) => line.trim().replace(/^- /, ""));

  const pickValue = (prefix: string) =>
    lines.find((line) => line.startsWith(prefix))?.replace(prefix, "").trim() ?? null;

  return {
    defaultOrganization: pickValue("Default Organization: "),
    defaultProject: pickValue("Default Project: "),
    method: pickValue("  Method: "),
    scopes,
    server: pickValue("Sentry Server: "),
    user: pickValue("  User: "),
  };
}

async function runSentryCliInfo(
  runner: CommandRunner,
  timeoutSeconds: number,
): Promise<{ diagnostics: Diagnostic[]; info: SentryCliInfo | null }> {
  const result = await runner.run({
    command: ["sentry-cli", "info"],
    timeoutMs: timeoutSeconds * 1_000,
  });

  if (result.timedOut) {
    return {
      diagnostics: [diagnostic("SENTRY_CLI_TIMEOUT", "sentry-cli info timed out.")],
      info: null,
    };
  }
  if ((result.exitCode ?? 1) !== 0) {
    return {
      diagnostics: [
        diagnostic(
          "SENTRY_CLI_FAILED",
          "sentry-cli info failed.",
          result.stderr || `exit=${result.exitCode ?? "unknown"}`,
        ),
      ],
      info: null,
    };
  }

  return {
    diagnostics: [],
    info: parseCliInfo(result.stdout),
  };
}

async function runSentryCliReleases(
  runner: CommandRunner,
  env: SentryEnv,
  timeoutSeconds: number,
): Promise<{ diagnostics: Diagnostic[]; releases: string[] }> {
  if (!env.orgSlug || !env.projectSlug) {
    return {
      diagnostics: [diagnostic("SENTRY_PROJECT_MISSING", "Sentry org/project is missing; cannot run sentry-cli releases list.")],
      releases: [],
    };
  }

  const result = await runner.run({
    command: [
      "sentry-cli",
      "releases",
      "list",
      "--org",
      env.orgSlug,
      "--project",
      env.projectSlug,
      "--raw",
    ],
    timeoutMs: timeoutSeconds * 1_000,
  });

  if (result.timedOut) {
    return {
      diagnostics: [diagnostic("SENTRY_CLI_TIMEOUT", "sentry-cli releases list timed out.")],
      releases: [],
    };
  }
  if ((result.exitCode ?? 1) !== 0) {
    return {
      diagnostics: [
        diagnostic(
          "SENTRY_CLI_FAILED",
          "sentry-cli releases list failed.",
          result.stderr || `exit=${result.exitCode ?? "unknown"}`,
        ),
      ],
      releases: [],
    };
  }

  return {
    diagnostics: [],
    releases: result.stdout
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter((line) => line.length > 0)
      .slice(0, 10),
  };
}

async function resolveProjectMeta(
  env: SentryEnv,
  timeoutSeconds: number,
  fetchImpl: typeof fetch,
): Promise<{ diagnostics: Diagnostic[]; project: SentryProjectMeta | null }> {
  if (!env.orgSlug || !env.projectSlug) {
    return { diagnostics: [], project: null };
  }

  const response = await sentryRequest<Record<string, unknown>>(
    env,
    `/projects/${env.orgSlug}/${env.projectSlug}/`,
    timeoutSeconds,
    fetchImpl,
  );

  return {
    diagnostics: response.diagnostics,
    project: response.data ? normalizeProjectMeta(response.data) : null,
  };
}

async function executeCounts(options: ProviderCommandOptions): Promise<ProviderExecution> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const { diagnostics: envDiagnostics, env } = getSentryEnv(options.profile);
  const runner = options.runner ?? bunCommandRunner;
  const cliInfo = await runSentryCliInfo(runner, options.timeoutSeconds);
  const now = options.now ?? new Date();
  const primary = options.window ?? defaultWindow(now);
  const compare = options.compareWindow;

  if (envDiagnostics.length > 0) {
    const warnings = [...envDiagnostics, ...cliInfo.diagnostics];
    const section = makeSection({
      id: "sentry-counts",
      title: "Sentry counts",
      status: "unavailable",
      source: "sentry-api",
      backend: "api",
      summary: "Sentry counts are unavailable because API configuration is incomplete.",
      freshness: freshness("unavailable", "No Sentry API request could run."),
      warnings,
      errors: [],
      data: {
        cliInfo: cliInfo.info,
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

  const statsPath = `/projects/${env.orgSlug}/${env.projectSlug}/stats/?stat=received&since=${unixSeconds(primary.start)}&until=${unixSeconds(primary.end)}&resolution=${resolutionForWindow(primary.start, primary.end)}`;
  const issuesPath = options.window
    ? `/projects/${env.orgSlug}/${env.projectSlug}/issues/?query=${encodeURIComponent(`is:unresolved environment:${options.profile.config.sentry.environment}`)}&start=${encodeURIComponent(primary.start.toISOString())}&end=${encodeURIComponent(primary.end.toISOString())}&limit=${options.profile.config.sentry.topIssuesLimit}`
    : `/projects/${env.orgSlug}/${env.projectSlug}/issues/?query=${encodeURIComponent(`is:unresolved environment:${options.profile.config.sentry.environment}`)}&statsPeriod=24h&limit=${options.profile.config.sentry.topIssuesLimit}`;
  const comparePath =
    compare
      ? `/projects/${env.orgSlug}/${env.projectSlug}/stats/?stat=received&since=${unixSeconds(compare.start)}&until=${unixSeconds(compare.end)}&resolution=${resolutionForWindow(compare.start, compare.end)}`
      : null;

  const [statsResponse, issuesResponse, compareResponse] = await Promise.all([
    sentryRequest<unknown>(env, statsPath, options.timeoutSeconds, fetchImpl),
    sentryRequest<unknown>(env, issuesPath, options.timeoutSeconds, fetchImpl),
    comparePath ? sentryRequest<unknown>(env, comparePath, options.timeoutSeconds, fetchImpl) : Promise.resolve({ data: null, diagnostics: [] }),
  ]);

  const warnings = [
    ...envDiagnostics,
    ...cliInfo.diagnostics,
    ...statsResponse.diagnostics,
    ...issuesResponse.diagnostics,
    ...compareResponse.diagnostics,
  ];
  const series = normalizeStats(statsResponse.data);
  const compareSeries = normalizeStats(compareResponse.data);
  const issues = normalizeIssues(issuesResponse.data);
  const received = series.reduce((total, point) => total + point.value, 0);
  const compareReceived = compareSeries.reduce((total, point) => total + point.value, 0);
  const summary =
    compareSeries.length === 0
      ? `Sentry recorded ${received} received events in the selected window.`
      : `Sentry recorded ${received} received events (${received - compareReceived >= 0 ? "+" : ""}${received - compareReceived} vs compare window).`;

  const section = makeSection({
    id: "sentry-counts",
    title: "Sentry counts",
    status: warnings.length > 0 ? "partial" : "ok",
    source: "sentry-api",
    backend: "api",
    summary,
    freshness: freshness("fresh", "Sentry counts come from the live project stats and issue APIs.", {
      observedAt: now.toISOString(),
      maxAgeSeconds: 300,
    }),
    warnings,
    errors: [],
    data: {
      cliInfo: cliInfo.info,
      compareSeries,
      issues,
      received,
      compareReceived,
      series,
      source: "sentry-api",
      topIssues: issues,
    },
  });

  return {
    section,
    summary,
    data: section.data as Record<string, unknown>,
    warnings,
    freshness: section.freshness,
  };
}

async function executeIssues(options: ProviderCommandOptions): Promise<ProviderExecution> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const { diagnostics: envDiagnostics, env } = getSentryEnv(options.profile);
  const runner = options.runner ?? bunCommandRunner;
  const cliInfo = await runSentryCliInfo(runner, options.timeoutSeconds);

  if (envDiagnostics.length > 0) {
    const warnings = [...envDiagnostics, ...cliInfo.diagnostics];
    const section = makeSection({
      id: "sentry-issues",
      title: "Sentry issues",
      status: "unavailable",
      source: "sentry-api",
      backend: "api",
      summary: "Sentry issues are unavailable because API configuration is incomplete.",
      freshness: freshness("unavailable", "No Sentry API request could run."),
      warnings,
      errors: [],
      data: {
        cliInfo: cliInfo.info,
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

  const issueWindowQuery = options.window
    ? `&start=${encodeURIComponent(options.window.start.toISOString())}&end=${encodeURIComponent(options.window.end.toISOString())}`
    : "&statsPeriod=24h";
  const issuesPath = `/projects/${env.orgSlug}/${env.projectSlug}/issues/?query=${encodeURIComponent(`environment:${options.profile.config.sentry.environment}`)}${issueWindowQuery}&limit=${options.profile.config.sentry.topIssuesLimit}`;
  const issuesResponse = await sentryRequest<unknown>(env, issuesPath, options.timeoutSeconds, fetchImpl);
  const issues = normalizeIssues(issuesResponse.data);
  const warnings = [...envDiagnostics, ...cliInfo.diagnostics, ...issuesResponse.diagnostics];

  let issueEvents: Record<string, unknown>[] = [];
  if (options.depth === "deep" && issues[0]?.id) {
    const eventsResponse = await sentryRequest<unknown>(
      env,
      `/organizations/${env.orgSlug}/issues/${issues[0].id}/events/?limit=5&full=true&environment=${encodeURIComponent(options.profile.config.sentry.environment)}`,
      options.timeoutSeconds,
      fetchImpl,
    );
    warnings.push(...eventsResponse.diagnostics);
    if (Array.isArray(eventsResponse.data)) {
      issueEvents = eventsResponse.data.map((entry) => toRecord(entry));
    }
  }

  const summary =
    issues.length === 0
      ? "Sentry returned no project issues for the selected scope."
      : `Sentry returned ${issues.length} issues; top issue is ${issues[0]?.shortId}.`;

  const section = makeSection({
    id: "sentry-issues",
    title: "Sentry issues",
    status: warnings.length > 0 ? "partial" : "ok",
    source: "sentry-api",
    backend: "api",
    summary,
    freshness: freshness("fresh", "Sentry issues come from the live project issues API.", {
      observedAt: (options.now ?? new Date()).toISOString(),
      maxAgeSeconds: 300,
    }),
    warnings,
    errors: [],
    data: {
      cliInfo: cliInfo.info,
      issueEvents,
      issues,
      source: "sentry-api",
    },
  });

  return {
    section,
    summary,
    data: section.data as Record<string, unknown>,
    warnings,
    freshness: section.freshness,
  };
}

async function executeTags(options: ProviderCommandOptions): Promise<ProviderExecution> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const { diagnostics: envDiagnostics, env } = getSentryEnv(options.profile);
  const runner = options.runner ?? bunCommandRunner;
  const cliInfo = await runSentryCliInfo(runner, options.timeoutSeconds);

  if (envDiagnostics.length > 0) {
    const warnings = [...envDiagnostics, ...cliInfo.diagnostics];
    const section = makeSection({
      id: "sentry-tags",
      title: "Sentry tags",
      status: "unavailable",
      source: "sentry-api",
      backend: "api",
      summary: "Sentry tags are unavailable because API configuration is incomplete.",
      freshness: freshness("unavailable", "No Sentry API request could run."),
      warnings,
      errors: [],
      data: {
        cliInfo: cliInfo.info,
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

  const tagKeys = ["environment", "release"];
  const responses = await Promise.all(
    tagKeys.map((key) =>
      sentryRequest<unknown>(
        env,
        `/projects/${env.orgSlug}/${env.projectSlug}/tags/${key}/values/?limit=10`,
        options.timeoutSeconds,
        fetchImpl,
      ),
    ),
  );

  const warnings = [...envDiagnostics, ...cliInfo.diagnostics, ...responses.flatMap((response) => response.diagnostics)];
  const tags = Object.fromEntries(
    tagKeys.map((key, index) => [key, normalizeTagValues(responses[index]?.data)]),
  );
  const summary = `Sentry tag distributions returned ${tagKeys.length} default tag sets.`;

  const section = makeSection({
    id: "sentry-tags",
    title: "Sentry tags",
    status: warnings.length > 0 ? "partial" : "ok",
    source: "sentry-api",
    backend: "api",
    summary,
    freshness: freshness("fresh", "Sentry tag distributions come from the live project tags API.", {
      observedAt: (options.now ?? new Date()).toISOString(),
      maxAgeSeconds: 300,
    }),
    warnings,
    errors: [],
    data: {
      cliInfo: cliInfo.info,
      source: "sentry-api",
      tags,
    },
  });

  return {
    section,
    summary,
    data: section.data as Record<string, unknown>,
    warnings,
    freshness: section.freshness,
  };
}

async function executeReleases(options: ProviderCommandOptions): Promise<ProviderExecution> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const { diagnostics: envDiagnostics, env } = getSentryEnv(options.profile);
  const runner = options.runner ?? bunCommandRunner;
  const cliInfo = await runSentryCliInfo(runner, options.timeoutSeconds);
  const projectMeta = await resolveProjectMeta(env, options.timeoutSeconds, fetchImpl);

  const warnings = [...envDiagnostics, ...cliInfo.diagnostics, ...projectMeta.diagnostics];
  const releasesResponse = projectMeta.project
    ? await sentryRequest<unknown>(
        env,
        `/organizations/${env.orgSlug}/releases/?project=${projectMeta.project.id}&per_page=10`,
        options.timeoutSeconds,
        fetchImpl,
      )
    : { data: null, diagnostics: [] as Diagnostic[] };
  warnings.push(...releasesResponse.diagnostics);
  let releases = projectMeta.project ? normalizeReleases(releasesResponse.data) : [];

  if (releases.length === 0) {
    const cliReleases = await runSentryCliReleases(runner, env, options.timeoutSeconds);
    warnings.push(...cliReleases.diagnostics);
    releases = cliReleases.releases.map((version, index) => ({
      dateCreated: null,
      deployCount: 0,
      id: index,
      lastDeploy: null,
      newGroups: 0,
      version,
    }));
  }

  const summary =
    releases.length === 0
      ? "No Sentry releases were available from the API or CLI fallback."
      : `Sentry returned ${releases.length} recent releases.`;

  const section = makeSection({
    id: "sentry-releases",
    title: "Sentry releases",
    status: warnings.length > 0 ? "partial" : "ok",
    source: releases.some((release) => release.dateCreated !== null) ? "sentry-api" : "sentry-cli",
    backend: releases.some((release) => release.dateCreated !== null) ? "api" : "cli",
    summary,
    freshness: freshness("fresh", "Sentry releases come from the live releases API or sentry-cli fallback.", {
      observedAt: (options.now ?? new Date()).toISOString(),
      maxAgeSeconds: 300,
    }),
    warnings,
    errors: [],
    data: {
      cliInfo: cliInfo.info,
      project: projectMeta.project,
      releases,
    },
  });

  return {
    section,
    summary,
    data: section.data as Record<string, unknown>,
    warnings,
    freshness: section.freshness,
  };
}

export async function executeSentryCommand(
  command: SentryCommandName,
  options: ProviderCommandOptions,
): Promise<ProviderExecution> {
  switch (command) {
    case "counts":
      return executeCounts(options);
    case "issues":
      return executeIssues(options);
    case "tags":
      return executeTags(options);
    case "releases":
      return executeReleases(options);
  }
}
