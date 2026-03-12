import type { ProviderCommandOptions, ProviderExecution } from "../core/provider";
import type { ResolvedProfile } from "../core/profile";
import { buildCommandResult, diagnostic, freshness, makeSection, type CommandContextSummary, type CommandResult, type Diagnostic, type SectionResult } from "../core/result";
import type { CommandRunner } from "../core/runner";
import { bunCommandRunner } from "../core/runner";
import { executeCloudflareCommand } from "../providers/cloudflare";
import { executePostgresCommand } from "../providers/postgres";
import { executeRailwayCommand } from "../providers/railway";
import { executeSentryCommand } from "../providers/sentry";

interface InfraReportOptions {
  context: CommandContextSummary;
  dependencies?: {
    cloudflareExecutor?: typeof executeCloudflareCommand;
    postgresExecutor?: typeof executePostgresCommand;
    railwayExecutor?: typeof executeRailwayCommand;
    sentryExecutor?: typeof executeSentryCommand;
  };
  now: Date;
  profile: ResolvedProfile;
  runner?: CommandRunner;
  fetchImpl?: typeof fetch;
}

interface HealthCheckResult {
  diagnostics: Diagnostic[];
  expectedStatus: number;
  id: string;
  label: string;
  ok: boolean;
  statusCode: number | null;
  url: string;
}

function toRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

async function runHealthChecks(
  profile: ResolvedProfile,
  timeoutSeconds: number,
  fetchImpl: typeof fetch,
): Promise<HealthCheckResult[]> {
  return Promise.all(
    profile.config.healthChecks.map(async (check) => {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), timeoutSeconds * 1_000);

      try {
        const response = await fetchImpl(check.url, {
          signal: controller.signal,
        });
        const ok = response.status === check.expectedStatus;
        return {
          diagnostics: ok
            ? []
            : [
                diagnostic(
                  "HEALTHCHECK_STATUS_MISMATCH",
                  `${check.label} returned ${response.status}`,
                  `${check.url} expected ${check.expectedStatus}`,
                ),
              ],
          expectedStatus: check.expectedStatus,
          id: check.id,
          label: check.label,
          ok,
          statusCode: response.status,
          url: check.url,
        };
      } catch (error) {
        return {
          diagnostics: [
            diagnostic(
              "HEALTHCHECK_FAILED",
              `${check.label} could not be reached`,
              error instanceof Error ? error.message : String(error),
            ),
          ],
          expectedStatus: check.expectedStatus,
          id: check.id,
          label: check.label,
          ok: false,
          statusCode: null,
          url: check.url,
        };
      } finally {
        clearTimeout(timeout);
      }
    }),
  );
}

function providerOptions(
  profile: ResolvedProfile,
  context: CommandContextSummary,
  now: Date,
  fetchImpl: typeof fetch,
  runner: CommandRunner,
): ProviderCommandOptions {
  const primaryWindow = context.window.start && context.window.end
    ? {
        start: new Date(context.window.start),
        end: new Date(context.window.end),
        label: context.window.label ?? "",
        strategy: context.window.strategy as "complete" | "explicit",
        timezone: context.window.timezone,
      }
    : null;
  const compareWindow = context.window.compareWindow
    ? {
        start: new Date(context.window.compareWindow.start),
        end: new Date(context.window.compareWindow.end),
        label: context.window.compareWindow.label,
        strategy: "explicit" as const,
        timezone: context.window.timezone,
      }
    : null;

  return {
    backend: context.options.backend as ProviderCommandOptions["backend"],
    compareWindow,
    depth: context.options.depth as ProviderCommandOptions["depth"],
    fetchImpl,
    now,
    profile,
    runner,
    timeoutSeconds: context.options.timeoutSeconds,
    window: primaryWindow,
  };
}

function mergeRailwaySection(
  healthExecution: ProviderExecution,
  deploysExecution: ProviderExecution,
  logsExecution: ProviderExecution | null,
): SectionResult {
  const warnings = [
    ...healthExecution.warnings,
    ...deploysExecution.warnings,
    ...(logsExecution?.warnings ?? []),
  ];
  const status =
    healthExecution.section.status === "ok" &&
    deploysExecution.section.status === "ok" &&
    (!logsExecution || logsExecution.section.status === "ok")
      ? "ok"
      : "partial";

  const healthData = toRecord(healthExecution.data);
  const services = Array.isArray(healthData.services) ? healthData.services : [];
  const healthyServices = services.filter((service) => {
    const record = toRecord(service);
    return record.status === "SUCCESS" && record.stopped !== true;
  }).length;
  const logsData = logsExecution ? toRecord(logsExecution.data) : null;
  const logGroups = logsData && Array.isArray(logsData.logsByService) ? logsData.logsByService.length : 0;

  return makeSection({
    id: "railway",
    title: "Railway",
    status,
    source: "railway-cli",
    backend: "cli",
    summary: logsExecution
      ? `${healthyServices}/${services.length} Railway services healthy; deploy history included; anomaly-triggered logs fetched from ${logGroups} services.`
      : `${healthyServices}/${services.length} Railway services healthy; deploy history included.`,
    freshness: healthExecution.freshness,
    warnings,
    errors: [],
    data: {
      deploys: deploysExecution.data,
      health: healthExecution.data,
      logs: logsExecution?.data ?? null,
    },
  });
}

function countCloudflare5xx(execution: ProviderExecution): number {
  const anomalies = toRecord(execution.data).anomalies;
  const anomalyCount = asNumber(toRecord(anomalies).edge5xxCount);
  if (anomalyCount !== null) {
    return anomalyCount;
  }

  const current = toRecord(toRecord(execution.data).current);
  const statusMix = Array.isArray(current.statusMix) ? current.statusMix : [];
  return statusMix.reduce((total, row) => {
    const record = toRecord(row);
    const statusCode = asNumber(record.statusCode) ?? 0;
    const count = asNumber(record.count) ?? 0;
    return statusCode >= 500 ? total + count : total;
  }, 0);
}

function mergeCloudflareSection(
  trafficExecution: ProviderExecution,
  edgeErrorsExecution: ProviderExecution | null,
): SectionResult {
  const warnings = [...trafficExecution.warnings, ...(edgeErrorsExecution?.warnings ?? [])];
  const status =
    trafficExecution.section.status === "ok" && (!edgeErrorsExecution || edgeErrorsExecution.section.status === "ok")
      ? "ok"
      : "partial";

  return makeSection({
    id: "cloudflare",
    title: "Cloudflare",
    status,
    source: "cloudflare-graphql",
    backend: "api",
    summary: edgeErrorsExecution
      ? `${trafficExecution.summary} Edge-error drill-down was fetched because 5xx activity crossed the anomaly threshold.`
      : trafficExecution.summary,
    freshness: trafficExecution.freshness,
    warnings,
    errors: [],
    data: {
      edgeErrors: edgeErrorsExecution?.data ?? null,
      traffic: trafficExecution.data,
    },
  });
}

function sentryNeedsDrillDown(countsExecution: ProviderExecution): boolean {
  const topIssues = Array.isArray(toRecord(countsExecution.data).topIssues)
    ? (toRecord(countsExecution.data).topIssues as unknown[])
    : Array.isArray(toRecord(countsExecution.data).issues)
      ? (toRecord(countsExecution.data).issues as unknown[])
    : [];
  return topIssues.length > 0;
}

function mergeSentrySection(
  countsExecution: ProviderExecution,
  issuesExecution: ProviderExecution | null,
): SectionResult {
  const warnings = [...countsExecution.warnings, ...(issuesExecution?.warnings ?? [])];
  const status =
    countsExecution.section.status === "ok" && (!issuesExecution || issuesExecution.section.status === "ok")
      ? "ok"
      : "partial";

  return makeSection({
    id: "sentry",
    title: "Sentry",
    status,
    source: "sentry-api",
    backend: issuesExecution?.section.backend ?? countsExecution.section.backend,
    summary: issuesExecution
      ? `${countsExecution.summary} Issue drill-down was fetched because unresolved issues were present.`
      : countsExecution.summary,
    freshness: countsExecution.freshness,
    warnings,
    errors: [],
    data: {
      counts: countsExecution.data,
      issues: issuesExecution?.data ?? null,
    },
  });
}

function buildPreflightSection(
  context: CommandContextSummary,
  healthChecks: HealthCheckResult[],
  sections: SectionResult[],
): SectionResult {
  const warnings = [
    ...healthChecks.flatMap((result) => result.diagnostics),
    ...sections
      .filter((section) => section.status !== "ok")
      .map((section) =>
        diagnostic(
          "SECTION_DEGRADED",
          `${section.title} is ${section.status}`,
          section.summary,
        ),
      ),
  ];
  const availableSections = sections.filter((section) => section.available).map((section) => section.id);
  const unavailableSections = sections.filter((section) => !section.available).map((section) => section.id);

  return makeSection({
    id: "preflight",
    title: "Preflight",
    status: warnings.length > 0 ? "partial" : "ok",
    source: "lp-obs",
    backend: "local",
    summary:
      unavailableSections.length === 0
        ? `All required sections are available for ${context.window.label ?? "the selected window"}.`
        : `${availableSections.length} sections available; ${unavailableSections.length} sections unavailable.`,
    freshness: freshness("fresh", "Preflight combines live provider checks and public health endpoints.", {
      observedAt: context.invokedAt,
      maxAgeSeconds: 60,
    }),
    warnings,
    errors: [],
    data: {
      availableSections,
      healthChecks,
      unavailableSections,
      window: context.window,
    },
  });
}

function summarizeReport(sections: SectionResult[]): string {
  const ok = sections.filter((section) => section.status === "ok").length;
  const degraded = sections.filter((section) => section.status === "partial").length;
  const unavailable = sections.filter((section) => section.status === "unavailable").length;
  return `${ok} sections healthy, ${degraded} degraded, ${unavailable} unavailable.`;
}

export async function executeInfraReport(options: InfraReportOptions): Promise<CommandResult> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const runner = options.runner ?? bunCommandRunner;
  const railwayExecutor = options.dependencies?.railwayExecutor ?? executeRailwayCommand;
  const cloudflareExecutor = options.dependencies?.cloudflareExecutor ?? executeCloudflareCommand;
  const postgresExecutor = options.dependencies?.postgresExecutor ?? executePostgresCommand;
  const sentryExecutor = options.dependencies?.sentryExecutor ?? executeSentryCommand;
  const providerOpts = providerOptions(options.profile, options.context, options.now, fetchImpl, runner);

  const [healthChecks, railwayHealth, railwayDeploys, cloudflareTraffic, sentryCounts, postgresFreshness, eventsSection] =
    await Promise.all([
      runHealthChecks(options.profile, options.context.options.timeoutSeconds, fetchImpl),
      railwayExecutor("health", providerOpts),
      railwayExecutor("deploys", providerOpts),
      cloudflareExecutor("traffic", providerOpts),
      sentryExecutor("counts", providerOpts),
      postgresExecutor("freshness", providerOpts),
      postgresExecutor("events", providerOpts),
    ]);

  const railwayNeedsLogs = railwayHealth.section.status !== "ok" || countCloudflare5xx(cloudflareTraffic) >= 5;
  const cloudflareNeedsEdgeErrors = countCloudflare5xx(cloudflareTraffic) >= 5;
  const sentryIssues = sentryNeedsDrillDown(sentryCounts);

  const [railwayLogs, cloudflareEdgeErrors, sentryIssuesExecution] = await Promise.all([
    railwayNeedsLogs ? railwayExecutor("logs", providerOpts) : Promise.resolve(null),
    cloudflareNeedsEdgeErrors ? cloudflareExecutor("edge-errors", providerOpts) : Promise.resolve(null),
    sentryIssues ? sentryExecutor("issues", { ...providerOpts, depth: "deep" }) : Promise.resolve(null),
  ]);

  const railwaySection = mergeRailwaySection(railwayHealth, railwayDeploys, railwayLogs);
  const cloudflareSection = mergeCloudflareSection(cloudflareTraffic, cloudflareEdgeErrors);
  const sentrySection = mergeSentrySection(sentryCounts, sentryIssuesExecution);
  const sections = [
    railwaySection,
    cloudflareSection,
    sentrySection,
    makeSection({
      id: "postgres",
      title: "Postgres",
      status: postgresFreshness.section.status,
      source: postgresFreshness.section.source,
      backend: postgresFreshness.section.backend,
      summary: postgresFreshness.summary,
      freshness: postgresFreshness.freshness,
      warnings: postgresFreshness.warnings,
      errors: [],
      data: postgresFreshness.data,
    }),
    makeSection({
      id: "events",
      title: "Events",
      status: eventsSection.section.status,
      source: eventsSection.section.source,
      backend: eventsSection.section.backend,
      summary: eventsSection.summary,
      freshness: eventsSection.freshness,
      warnings: eventsSection.warnings,
      errors: [],
      data: eventsSection.data,
    }),
  ];
  const preflight = buildPreflightSection(options.context, healthChecks, sections);
  const reportSections = [preflight, ...sections];

  return buildCommandResult({
    kind: "report",
    context: options.context,
    summary: summarizeReport(reportSections),
    sections: reportSections,
    data: {
      anomalyTriggers: {
        cloudflareEdgeErrors: cloudflareNeedsEdgeErrors,
        railwayLogs: railwayNeedsLogs,
        sentryIssues,
      },
    },
    freshness: freshness("fresh", "Report freshness is derived from the underlying live provider sections.", {
      observedAt: options.context.invokedAt,
      maxAgeSeconds: 300,
    }),
  });
}
