import type { ResolvedProfile } from "../core/profile";
import {
  diagnostic,
  freshness,
  makeSection,
  type Diagnostic,
  type FreshnessInfo,
  type SectionResult,
} from "../core/result";
import type { CommandRunner } from "../core/runner";
import { bunCommandRunner } from "../core/runner";
import type { ResolvedWindow } from "../core/window";

interface RailwayCommandOptions {
  profile: ResolvedProfile;
  timeoutSeconds: number;
  window: ResolvedWindow | null;
  runner?: CommandRunner;
}

interface RailwayExecution {
  section: SectionResult;
  summary: string;
  data: Record<string, unknown>;
  warnings: Diagnostic[];
  freshness: FreshnessInfo;
}

interface RailwayServiceContext {
  serviceId: string | null;
  serviceName: string;
  latestDeploymentId: string | null;
  latestDeploymentStatus: string | null;
  latestDeploymentCreatedAt: string | null;
  latestCliMessage: string | null;
  healthcheckPath: string | null;
  domains: string[];
  sourceRepo: string | null;
  startCommand: string | null;
}

interface RailwayCommandFailure {
  serviceName: string;
  diagnostic: Diagnostic;
}

type RailwayCommandName = "health" | "deploys" | "logs" | "variables";

function uniqueServices(profile: ResolvedProfile): string[] {
  return Array.from(
    new Set([
      ...profile.config.railway.defaultServices,
      profile.config.railway.databaseServiceName,
    ]),
  );
}

function advancedCapabilities() {
  return {
    deploymentRuntimeLogs: {
      available: false,
      source: "railway-public-api",
      summary: "Deferred beyond the CLI-backed WP-02A implementation.",
    },
    deploymentHttpLogs: {
      available: false,
      source: "railway-public-api",
      summary: "Deferred beyond the CLI-backed WP-02A implementation.",
    },
    renderedVariables: {
      available: false,
      source: "railway-public-api",
      summary: "Deferred beyond the CLI-backed WP-02A implementation.",
    },
    environmentLogs: {
      available: false,
      source: "railway-public-api",
      summary: "Deferred beyond the CLI-backed WP-02A implementation.",
    },
    auditExports: {
      available: false,
      source: "railway-public-api",
      summary: "Deferred beyond the CLI-backed WP-02A implementation.",
    },
  };
}

function parseJson<T>(payload: string, label: string): T {
  try {
    return JSON.parse(payload) as T;
  } catch (error) {
    throw new Error(`${label} returned invalid JSON: ${(error as Error).message}`);
  }
}

export function parseRailwayJsonLines(payload: string): Array<Record<string, unknown>> {
  const trimmed = payload.trim();
  if (!trimmed) {
    return [];
  }

  if (trimmed.startsWith("[")) {
    return parseJson<Array<Record<string, unknown>>>(trimmed, "railway logs");
  }

  return trimmed
    .split(/\r?\n/)
    .filter((line) => line.trim().length > 0)
    .map((line) => parseJson<Record<string, unknown>>(line, "railway logs line"));
}

function redactValue(value: unknown): string | null {
  if (value === null || value === undefined || value === "") {
    return null;
  }

  return "<redacted>";
}

export function normalizeVariableEntries(payload: unknown): Array<Record<string, unknown>> {
  if (Array.isArray(payload)) {
    return payload.map((entry, index) => {
      if (!entry || typeof entry !== "object") {
        return {
          key: `entry-${index}`,
          value: null,
        };
      }

      const record = entry as Record<string, unknown>;
      const key =
        (typeof record.name === "string" && record.name) ||
        (typeof record.key === "string" && record.key) ||
        `entry-${index}`;

      return {
        key,
        value: redactValue(record.value),
        source: record.source ?? null,
      };
    });
  }

  if (payload && typeof payload === "object") {
    return Object.entries(payload as Record<string, unknown>).map(([key, value]) => ({
      key,
      value: redactValue(value),
    }));
  }

  return [];
}

function buildCommandFailure(serviceName: string, result: { exitCode: number | null; stderr: string; timedOut: boolean }) {
  if (result.timedOut) {
    return {
      serviceName,
      diagnostic: diagnostic(
        "RAILWAY_TIMEOUT",
        `Railway CLI timed out while querying ${serviceName}`,
        result.stderr || undefined,
      ),
    } satisfies RailwayCommandFailure;
  }

  return {
    serviceName,
    diagnostic: diagnostic(
      "RAILWAY_CLI_FAILED",
      `Railway CLI failed while querying ${serviceName}`,
      result.stderr || `exit code ${result.exitCode ?? "unknown"}`,
    ),
  } satisfies RailwayCommandFailure;
}

async function runRailwayJsonCommand<T>(
  command: string[],
  timeoutSeconds: number,
  runner: CommandRunner,
  label: string,
): Promise<{ data: T | null; failure: RailwayCommandFailure | null }> {
  const result = await runner.run({
    command,
    timeoutMs: timeoutSeconds * 1000,
  });

  if (result.timedOut || (result.exitCode ?? 1) !== 0) {
    const targetService = command.includes("--service")
      ? command[command.indexOf("--service") + 1] ?? label
      : label;
    return {
      data: null,
      failure: buildCommandFailure(targetService, result),
    };
  }

  return {
    data: parseJson<T>(result.stdout, label),
    failure: null,
  };
}

function mapRailwayContext(payload: Record<string, unknown>, environmentName: string): Map<string, RailwayServiceContext> {
  const map = new Map<string, RailwayServiceContext>();
  const environments = (((payload.environments as Record<string, unknown> | undefined)?.edges ??
    []) as Array<Record<string, unknown>>);
  const environmentEdge = environments.find((edge) => {
    const node = edge.node as Record<string, unknown> | undefined;
    return node?.name === environmentName;
  });

  const serviceInstances =
    (((environmentEdge?.node as Record<string, unknown> | undefined)?.serviceInstances as
      | Record<string, unknown>
      | undefined)?.edges ?? []) as Array<Record<string, unknown>>;

  for (const edge of serviceInstances) {
    const node = edge.node as Record<string, unknown>;
    const latestDeployment = node.latestDeployment as Record<string, unknown> | undefined;
    const meta = latestDeployment?.meta as Record<string, unknown> | undefined;
    const serviceManifest = meta?.serviceManifest as Record<string, unknown> | undefined;
    const deployManifest = serviceManifest?.deploy as Record<string, unknown> | undefined;
    const domains = node.domains as Record<string, unknown> | undefined;
    const customDomains = (domains?.customDomains ?? []) as Array<Record<string, unknown>>;
    const serviceDomains = (domains?.serviceDomains ?? []) as Array<Record<string, unknown>>;
    const allDomains = [...customDomains, ...serviceDomains]
      .map((domain) => domain.domain)
      .filter((domain): domain is string => typeof domain === "string");

    map.set(node.serviceName as string, {
      serviceId: (node.serviceId as string) ?? null,
      serviceName: node.serviceName as string,
      latestDeploymentId: (latestDeployment?.id as string) ?? null,
      latestDeploymentStatus: (latestDeployment?.status as string) ?? null,
      latestDeploymentCreatedAt: (latestDeployment?.createdAt as string) ?? null,
      latestCliMessage: ((meta?.cliMessage as string) ?? null),
      healthcheckPath: ((deployManifest?.healthcheckPath as string) ?? null),
      domains: allDomains,
      sourceRepo: (((node.source as Record<string, unknown> | undefined)?.repo as string) ?? null),
      startCommand: ((node.startCommand as string) ?? null),
    });
  }

  return map;
}

function buildHealthCheckUrls(context: RailwayServiceContext): string[] {
  if (!context.healthcheckPath) {
    return [];
  }

  return context.domains.map((domain) => `https://${domain}${context.healthcheckPath}`);
}

async function executeHealth(options: RailwayCommandOptions): Promise<RailwayExecution> {
  const runner = options.runner ?? bunCommandRunner;
  const environment = options.profile.config.railway.environmentName;
  const [statusContextResult, serviceStatusResult] = await Promise.all([
    runRailwayJsonCommand<Record<string, unknown>>(
      ["railway", "status", "--json"],
      options.timeoutSeconds,
      runner,
      "railway status",
    ),
    runRailwayJsonCommand<Array<Record<string, unknown>>>(
      ["railway", "service", "status", "--all", "--environment", environment, "--json"],
      options.timeoutSeconds,
      runner,
      "railway service status",
    ),
  ]);

  const failures = [statusContextResult.failure, serviceStatusResult.failure].filter(
    (failure): failure is RailwayCommandFailure => failure !== null,
  );

  const contextMap = statusContextResult.data
    ? mapRailwayContext(statusContextResult.data, environment)
    : new Map<string, RailwayServiceContext>();

  const services = (serviceStatusResult.data ?? []).map((entry) => {
    const context = contextMap.get(entry.name as string);
    return {
      id: (entry.id as string) ?? null,
      name: entry.name as string,
      status: (entry.status as string) ?? "UNKNOWN",
      stopped: Boolean(entry.stopped),
      deploymentId: (entry.deploymentId as string) ?? null,
      latestDeploymentCreatedAt: context?.latestDeploymentCreatedAt ?? null,
      latestCliMessage: context?.latestCliMessage ?? null,
      healthcheckPath: context?.healthcheckPath ?? null,
      healthcheckUrls: context ? buildHealthCheckUrls(context) : [],
      startCommand: context?.startCommand ?? null,
      sourceRepo: context?.sourceRepo ?? null,
    };
  });

  const unhealthy = services.filter((service) => service.status !== "SUCCESS" || service.stopped);
  const warnings = [
    ...failures.map((failure) => failure.diagnostic),
    ...unhealthy.map((service) =>
      diagnostic(
        "RAILWAY_SERVICE_UNHEALTHY",
        `${service.name} is ${service.status}${service.stopped ? " (stopped)" : ""}`,
      ),
    ),
  ];

  const status = failures.length > 0 || unhealthy.length > 0 ? "partial" : "ok";
  const summary =
    status === "ok"
      ? `${services.length} Railway services are healthy in ${environment}.`
      : `${services.length - unhealthy.length}/${services.length} Railway services are healthy in ${environment}.`;

  const section = makeSection({
    id: "railway-health",
    title: "Railway health",
    status,
    source: "railway-cli",
    backend: "cli",
    summary,
    freshness: freshness("fresh", "Railway status and service status are near-real-time.", {
      observedAt: new Date().toISOString(),
      maxAgeSeconds: 60,
    }),
    warnings,
    errors: [],
    data: {
      environment,
      services,
      advancedCapabilities: advancedCapabilities(),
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

async function executeDeploys(options: RailwayCommandOptions): Promise<RailwayExecution> {
  const runner = options.runner ?? bunCommandRunner;
  const environment = options.profile.config.railway.environmentName;
  const targetServices = uniqueServices(options.profile);
  const failures: RailwayCommandFailure[] = [];
  const deploymentsByService: Array<Record<string, unknown>> = [];

  for (const serviceName of targetServices) {
    const result = await runRailwayJsonCommand<Array<Record<string, unknown>>>(
      [
        "railway",
        "deployment",
        "list",
        "--service",
        serviceName,
        "--environment",
        environment,
        "--limit",
        "5",
        "--json",
      ],
      options.timeoutSeconds,
      runner,
      "railway deployment list",
    );

    if (result.failure) {
      failures.push(result.failure);
      continue;
    }

    deploymentsByService.push({
      serviceName,
      deployments: (result.data ?? []).map((deployment) => ({
        id: deployment.id ?? null,
        status: deployment.status ?? null,
        createdAt: deployment.createdAt ?? null,
        cliMessage: ((deployment.meta as Record<string, unknown> | undefined)?.cliMessage as string) ?? null,
        reason: ((deployment.meta as Record<string, unknown> | undefined)?.reason as string) ?? null,
        imageDigest:
          ((deployment.meta as Record<string, unknown> | undefined)?.imageDigest as string) ?? null,
      })),
    });
  }

  const warnings = failures.map((failure) => failure.diagnostic);
  const status = failures.length > 0 ? "partial" : "ok";
  const deploymentCount = deploymentsByService.reduce((count, service) => {
    const deployments = service.deployments as Array<unknown>;
    return count + deployments.length;
  }, 0);
  const summary =
    status === "ok"
      ? `Fetched ${deploymentCount} recent Railway deployments across ${deploymentsByService.length} services.`
      : `Fetched ${deploymentCount} recent Railway deployments with ${failures.length} service failure(s).`;

  const section = makeSection({
    id: "railway-deploys",
    title: "Railway deployments",
    status,
    source: "railway-cli",
    backend: "cli",
    summary,
    freshness: freshness("fresh", "Railway deployment history is near-real-time.", {
      observedAt: new Date().toISOString(),
      maxAgeSeconds: 120,
    }),
    warnings,
    errors: [],
    data: {
      environment,
      deploymentsByService,
      advancedCapabilities: advancedCapabilities(),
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

async function executeLogs(options: RailwayCommandOptions): Promise<RailwayExecution> {
  if (!options.window) {
    throw new Error("railway logs requires --last or --since/--until");
  }

  const runner = options.runner ?? bunCommandRunner;
  const environment = options.profile.config.railway.environmentName;
  const targetServices = uniqueServices(options.profile);
  const failures: RailwayCommandFailure[] = [];
  const logsByService: Array<Record<string, unknown>> = [];

  for (const serviceName of targetServices) {
    const result = await runner.run({
      command: [
        "railway",
        "logs",
        "--service",
        serviceName,
        "--environment",
        environment,
        "--json",
        "--since",
        options.window.start.toISOString(),
        "--until",
        options.window.end.toISOString(),
      ],
      timeoutMs: options.timeoutSeconds * 1000,
    });

    if (result.timedOut || (result.exitCode ?? 1) !== 0) {
      failures.push(buildCommandFailure(serviceName, result));
      continue;
    }

    logsByService.push({
      serviceName,
      records: parseRailwayJsonLines(result.stdout).map((record) => ({
        timestamp: record.timestamp ?? null,
        level: record.level ?? null,
        message: record.message ?? null,
      })),
    });
  }

  const warnings = failures.map((failure) => failure.diagnostic);
  const status = failures.length > 0 ? "partial" : "ok";
  const recordCount = logsByService.reduce((count, service) => {
    const records = service.records as Array<unknown>;
    return count + records.length;
  }, 0);
  const summary =
    status === "ok"
      ? `Fetched ${recordCount} Railway log records across ${logsByService.length} services.`
      : `Fetched ${recordCount} Railway log records with ${failures.length} service failure(s).`;

  const section = makeSection({
    id: "railway-logs",
    title: "Railway logs",
    status,
    source: "railway-cli",
    backend: "cli",
    summary,
    freshness: freshness("fresh", "Railway logs are near-real-time.", {
      observedAt: new Date().toISOString(),
      maxAgeSeconds: 60,
    }),
    warnings,
    errors: [],
    data: {
      environment,
      window: {
        start: options.window.start.toISOString(),
        end: options.window.end.toISOString(),
      },
      logsByService,
      advancedCapabilities: advancedCapabilities(),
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

async function executeVariables(options: RailwayCommandOptions): Promise<RailwayExecution> {
  const runner = options.runner ?? bunCommandRunner;
  const environment = options.profile.config.railway.environmentName;
  const targetServices = uniqueServices(options.profile);
  const failures: RailwayCommandFailure[] = [];
  const variablesByService: Array<Record<string, unknown>> = [];

  for (const serviceName of targetServices) {
    const result = await runRailwayJsonCommand<unknown>(
      [
        "railway",
        "variable",
        "list",
        "--service",
        serviceName,
        "--environment",
        environment,
        "--json",
      ],
      options.timeoutSeconds,
      runner,
      "railway variable list",
    );

    if (result.failure) {
      failures.push(result.failure);
      continue;
    }

    variablesByService.push({
      serviceName,
      variables: normalizeVariableEntries(result.data),
    });
  }

  const warnings = failures.map((failure) => failure.diagnostic);
  const status = failures.length > 0 ? "partial" : "ok";
  const variableCount = variablesByService.reduce((count, service) => {
    const variables = service.variables as Array<unknown>;
    return count + variables.length;
  }, 0);
  const summary =
    status === "ok"
      ? `Fetched ${variableCount} Railway variables across ${variablesByService.length} services with values redacted.`
      : `Fetched ${variableCount} Railway variables with ${failures.length} service failure(s); values are redacted.`;

  const section = makeSection({
    id: "railway-variables",
    title: "Railway variables",
    status,
    source: "railway-cli",
    backend: "cli",
    summary,
    freshness: freshness("fresh", "Railway variables reflect current environment configuration.", {
      observedAt: new Date().toISOString(),
      maxAgeSeconds: 300,
    }),
    warnings,
    errors: [],
    data: {
      environment,
      variablesByService,
      advancedCapabilities: advancedCapabilities(),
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

export async function executeRailwayCommand(
  command: RailwayCommandName,
  options: RailwayCommandOptions,
): Promise<RailwayExecution> {
  switch (command) {
    case "health":
      return executeHealth(options);
    case "deploys":
      return executeDeploys(options);
    case "logs":
      return executeLogs(options);
    case "variables":
      return executeVariables(options);
  }
}
