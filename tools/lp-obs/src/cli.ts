import {
  BACKEND_MODES,
  CLI_SCHEMA_VERSION,
  COMMAND_TREE,
  COMPARE_MODES,
  DEPTH_MODES,
  GLOBAL_FLAGS,
  OUTPUT_FORMATS,
  isBackendMode,
  isCompareMode,
  isDepthMode,
  isOutputFormat,
  type BackendMode,
  type CompareMode,
  type DepthMode,
  type OutputFormat,
} from "./core/command-spec";
import { loadProfile, type ResolvedProfile } from "./core/profile";
import type { ProviderCommandOptions } from "./core/provider";
import { buildCommandResult, diagnostic, freshness, makeSection, type CommandContextSummary, type CommandResult } from "./core/result";
import { resolveWindow, type ResolvedWindow } from "./core/window";
import { executeCloudflareCommand } from "./providers/cloudflare";
import { executePostgresCommand } from "./providers/postgres";
import { executeRailwayCommand } from "./providers/railway";
import { executeInfraReport } from "./reports/infra";
import { executeSentryCommand } from "./providers/sentry";

interface ParsedFlags {
  profile: string;
  last?: string;
  since?: string;
  until?: string;
  compare: CompareMode;
  depth: DepthMode;
  format: OutputFormat;
  timeoutSeconds: number;
  strict: boolean;
  backend: BackendMode;
  posterId?: string;
  lineageId?: string;
}

interface ParsedInvocation {
  commandPath: string[];
  flags: ParsedFlags;
}

export interface CliExecution {
  result: CommandResult;
  output: string;
  exitCode: number;
}

function renderUsage(): string {
  const topLevel = Object.entries(COMMAND_TREE)
    .map(([name, spec]) => `  ${name}: ${Object.keys(spec.subcommands).join(", ")}`)
    .join("\n");
  const flags = GLOBAL_FLAGS.map((flag) => `  ${flag.name}: ${flag.summary}`).join("\n");

  return [
    "lp-obs command tree",
    topLevel,
    "",
    "Global flags",
    flags,
    "",
    "Examples",
    "  lp-obs doctor contract --format json",
    "  lp-obs report infra --profile production --last 5h --compare previous --format json",
    "  lp-obs cloudflare traffic --profile production --last 24h --format json",
    "  lp-obs postgres workflow-log --profile production --lineage-id <uuid> --format text",
  ].join("\n");
}

function parseFlags(argv: string[]): ParsedInvocation {
  const flags: ParsedFlags = {
    profile: "production",
    compare: "none",
    depth: "standard",
    format: "json",
    timeoutSeconds: 30,
    strict: false,
    backend: "auto",
  };
  const positionals: string[] = [];

  for (let index = 0; index < argv.length; index += 1) {
    const token = argv[index];

    if (!token.startsWith("--")) {
      positionals.push(token);
      continue;
    }

    if (token === "--help") {
      throw new Error(renderUsage());
    }

    if (token === "--strict") {
      flags.strict = true;
      continue;
    }

    const value = argv[index + 1];
    if (!value || value.startsWith("--")) {
      throw new Error(`Missing value for ${token}`);
    }

    switch (token) {
      case "--profile":
        flags.profile = value;
        break;
      case "--last":
        flags.last = value;
        break;
      case "--since":
        flags.since = value;
        break;
      case "--until":
        flags.until = value;
        break;
      case "--compare":
        if (!isCompareMode(value)) {
          throw new Error(`--compare must be one of: ${COMPARE_MODES.join(", ")}`);
        }
        flags.compare = value;
        break;
      case "--depth":
        if (!isDepthMode(value)) {
          throw new Error(`--depth must be one of: ${DEPTH_MODES.join(", ")}`);
        }
        flags.depth = value;
        break;
      case "--format":
        if (!isOutputFormat(value)) {
          throw new Error(`--format must be one of: ${OUTPUT_FORMATS.join(", ")}`);
        }
        flags.format = value;
        break;
      case "--timeout":
        flags.timeoutSeconds = Number(value);
        if (!Number.isFinite(flags.timeoutSeconds) || flags.timeoutSeconds <= 0) {
          throw new Error("--timeout must be a positive number of seconds");
        }
        break;
      case "--backend":
        if (!isBackendMode(value)) {
          throw new Error(`--backend must be one of: ${BACKEND_MODES.join(", ")}`);
        }
        flags.backend = value;
        break;
      case "--poster-id":
        flags.posterId = value;
        break;
      case "--lineage-id":
        flags.lineageId = value;
        break;
      default:
        throw new Error(`Unknown flag: ${token}`);
    }

    index += 1;
  }

  if (positionals.length === 0) {
    throw new Error(renderUsage());
  }

  if (flags.posterId && flags.lineageId) {
    throw new Error("--poster-id and --lineage-id are mutually exclusive");
  }

  return {
    commandPath: positionals,
    flags,
  };
}

function _extractRenderedLog(value: unknown): string | null {
  if (!value || typeof value !== "object") {
    return null;
  }

  const record = value as Record<string, unknown>;
  return typeof record.renderedLog === "string" ? record.renderedLog : null;
}

function renderText(result: CommandResult): string {
  const lines = [
    `command: ${result.context.commandPath.join(" ")}`,
    `profile: ${result.context.profile.name}`,
    `exit: ${result.exit.code} (${result.exit.classification})`,
    `summary: ${result.summary}`,
  ];

  if (result.context.window.label) {
    lines.push(`window: ${result.context.window.label}`);
  }

  const renderedLog = _extractRenderedLog(result.data) ?? _extractRenderedLog(result.sections[0]?.data);
  if (renderedLog) {
    lines.push("", renderedLog.trimEnd());
    return `${lines.join("\n")}\n`;
  }

  for (const section of result.sections) {
    lines.push(
      `section ${section.id}: ${section.status} available=${section.available} source=${section.source} backend=${section.backend}`,
    );
    lines.push(`  ${section.summary}`);
  }

  return `${lines.join("\n")}\n`;
}

function formatResult(result: CommandResult, format: OutputFormat): string {
  return format === "text" ? renderText(result) : `${JSON.stringify(result, null, 2)}\n`;
}

function getCommandSpec(commandPath: string[]) {
  if (commandPath.length < 2) {
    return null;
  }

  const [family, subcommand] = commandPath;
  const familySpec = COMMAND_TREE[family as keyof typeof COMMAND_TREE];
  if (!familySpec) {
    return null;
  }

  const subcommandSpec = familySpec.subcommands[subcommand];
  if (!subcommandSpec) {
    return null;
  }

  return { family, subcommand, subcommandSpec };
}

function buildContext(
  profile: ResolvedProfile,
  invocation: ParsedInvocation,
  now: Date,
  primaryWindow: ResolvedWindow | null,
  compareWindow: ResolvedWindow | null,
): CommandContextSummary {
  const options: CommandContextSummary["options"] = {
    format: invocation.flags.format,
    timeoutSeconds: invocation.flags.timeoutSeconds,
    depth: invocation.flags.depth,
    strict: invocation.flags.strict,
    backend: invocation.flags.backend,
  };
  if (invocation.flags.posterId) {
    options.posterId = invocation.flags.posterId;
  }
  if (invocation.flags.lineageId) {
    options.lineageId = invocation.flags.lineageId;
  }

  return {
    schemaVersion: CLI_SCHEMA_VERSION,
    commandPath: invocation.commandPath,
    invokedAt: now.toISOString(),
    profile: {
      name: profile.config.name,
      source: profile.source,
      path: profile.path,
      timezone: profile.config.timezone,
    },
    window: {
      start: primaryWindow?.start.toISOString() ?? null,
      end: primaryWindow?.end.toISOString() ?? null,
      timezone: profile.config.timezone,
      label: primaryWindow?.label ?? null,
      strategy: primaryWindow?.strategy ?? "not-applicable",
      compareMode: invocation.flags.compare,
      compareWindow: compareWindow
        ? {
            start: compareWindow.start.toISOString(),
            end: compareWindow.end.toISOString(),
            label: compareWindow.label,
          }
        : null,
    },
    options,
  };
}

function buildProviderOptions(
  profile: ResolvedProfile,
  invocation: ParsedInvocation,
  now: Date,
  primaryWindow: ResolvedWindow | null,
  compareWindow: ResolvedWindow | null,
): ProviderCommandOptions {
  return {
    backend: invocation.flags.backend,
    compareWindow,
    depth: invocation.flags.depth,
    lineageId: invocation.flags.lineageId ?? null,
    now,
    posterId: invocation.flags.posterId ?? null,
    profile,
    timeoutSeconds: invocation.flags.timeoutSeconds,
    window: primaryWindow,
  };
}

async function executeDoctorContract(invocation: ParsedInvocation, now: Date): Promise<CommandResult> {
  const profile = await loadProfile(invocation.flags.profile);
  const context = buildContext(profile, invocation, now, null, null);
  const section = makeSection({
    id: "contract",
    title: "CLI contract",
    status: "ok",
    source: "lp-obs-contract",
    backend: "local",
    summary: "Typed command tree, global flags, exit-code policy, and profile path resolved.",
    freshness: freshness("fresh", "Derived directly from checked-in command and contract definitions.", {
      observedAt: now.toISOString(),
      maxAgeSeconds: 0,
    }),
    warnings: [],
    errors: [],
    data: {
      commandTree: COMMAND_TREE,
      globalFlags: GLOBAL_FLAGS,
    },
  });

  return buildCommandResult({
    kind: "doctor",
    context,
    summary: "lp-obs contract is available and versioned.",
    sections: [section],
    data: {
      exitCodes: {
        success: 0,
        partial: 10,
        hardFailure: 20,
        usageOrConfig: 30,
      },
    },
    freshness: freshness("fresh", "Contract generated from the local repository state.", {
      observedAt: now.toISOString(),
      maxAgeSeconds: 0,
    }),
  });
}

async function executeDoctorProfile(invocation: ParsedInvocation, now: Date): Promise<CommandResult> {
  const profile = await loadProfile(invocation.flags.profile);
  const context = buildContext(profile, invocation, now, null, null);
  const warnings = profile.missingEnvRefs.map((missing) =>
    diagnostic(
      "ENV_REF_MISSING",
      `${missing.key} is not available in the current shell environment`,
      `Tried: ${missing.candidates.join(", ")}`,
    ),
  );
  const section = makeSection({
    id: "profile",
    title: "Profile validation",
    status: warnings.length > 0 ? "partial" : "ok",
    source: "lp-obs-profile",
    backend: "local",
    summary:
      warnings.length > 0
        ? "Profile schema is valid, but some env-backed references are missing from the shell."
        : "Profile schema and env-backed references resolved cleanly.",
    freshness: freshness("fresh", "Profile data comes from checked-in JSON and current env resolution.", {
      observedAt: now.toISOString(),
      maxAgeSeconds: 0,
    }),
    warnings,
    errors: [],
    data: {
      healthChecks: profile.config.healthChecks,
      missingEnvRefs: profile.missingEnvRefs,
      path: profile.path,
    },
  });

  return buildCommandResult({
    kind: "doctor",
    context,
    summary:
      warnings.length > 0
        ? "Selected profile is valid, but some env-backed references are currently missing."
        : "Selected profile is valid and fully resolved.",
    sections: [section],
    data: {
      defaults: profile.config.defaults,
    },
    warnings,
    freshness: freshness("fresh", "Profile validation runs against current files and current process env.", {
      observedAt: now.toISOString(),
      maxAgeSeconds: 0,
    }),
  });
}

async function executeProviderCommand(invocation: ParsedInvocation, now: Date): Promise<CommandResult> {
  const profile = await loadProfile(invocation.flags.profile);
  const resolved = resolveWindow({
    last: invocation.flags.last,
    since: invocation.flags.since,
    until: invocation.flags.until,
    compare: invocation.flags.compare,
    timezone: profile.config.timezone,
    now,
  });
  const context = buildContext(profile, invocation, now, resolved.primary, resolved.compare);
  const providerOptions = buildProviderOptions(profile, invocation, now, resolved.primary, resolved.compare);
  const spec = getCommandSpec(invocation.commandPath);

  if (!spec) {
    throw new Error(`Unsupported command path: ${invocation.commandPath.join(" ")}\n\n${renderUsage()}`);
  }

  let execution;
  switch (`${spec.family}:${spec.subcommand}`) {
    case "railway:health":
    case "railway:deploys":
    case "railway:logs":
    case "railway:variables":
      execution = await executeRailwayCommand(spec.subcommand as "health" | "deploys" | "logs" | "variables", providerOptions);
      break;
    case "cloudflare:traffic":
    case "cloudflare:edge-errors":
      execution = await executeCloudflareCommand(spec.subcommand as "traffic" | "edge-errors", providerOptions);
      break;
    case "postgres:validate":
    case "postgres:freshness":
    case "postgres:events":
    case "postgres:workflow-log":
      execution = await executePostgresCommand(
        spec.subcommand as "validate" | "freshness" | "events" | "workflow-log",
        providerOptions,
      );
      break;
    case "sentry:counts":
    case "sentry:issues":
    case "sentry:tags":
    case "sentry:releases":
      execution = await executeSentryCommand(spec.subcommand as "counts" | "issues" | "tags" | "releases", providerOptions);
      break;
    default:
      throw new Error(`Unsupported provider command path: ${invocation.commandPath.join(" ")}`);
  }

  return buildCommandResult({
    kind: "provider",
    context,
    summary: execution.summary,
    sections: [execution.section],
    data: execution.data,
    warnings: execution.warnings,
    freshness: execution.freshness,
  });
}

async function executeReport(invocation: ParsedInvocation, now: Date): Promise<CommandResult> {
  const profile = await loadProfile(invocation.flags.profile);
  const resolved = resolveWindow({
    last: invocation.flags.last,
    since: invocation.flags.since,
    until: invocation.flags.until,
    compare: invocation.flags.compare,
    timezone: profile.config.timezone,
    now,
  });

  if (!resolved.primary) {
    throw new Error("report infra requires --last or --since/--until");
  }

  return executeInfraReport({
    context: buildContext(profile, invocation, now, resolved.primary, resolved.compare),
    now,
    profile,
  });
}

function usageErrorResult(invocation: ParsedInvocation | null, message: string, now: Date): CommandResult {
  return buildCommandResult({
    kind: invocation?.commandPath[0] === "report" ? "report" : invocation?.commandPath[0] === "doctor" ? "doctor" : "provider",
    context: {
      schemaVersion: CLI_SCHEMA_VERSION,
      commandPath: invocation?.commandPath ?? [],
      invokedAt: now.toISOString(),
      profile: {
        name: invocation?.flags.profile ?? "unknown",
        source: "file",
        path: "",
        timezone: "UTC",
      },
      window: {
        start: null,
        end: null,
        timezone: "UTC",
        label: null,
        strategy: "not-applicable",
        compareMode: invocation?.flags.compare ?? "none",
        compareWindow: null,
      },
      options: {
        format: invocation?.flags.format ?? "json",
        timeoutSeconds: invocation?.flags.timeoutSeconds ?? 30,
        depth: invocation?.flags.depth ?? "standard",
        strict: invocation?.flags.strict ?? false,
        backend: invocation?.flags.backend ?? "auto",
      },
    },
    summary: message,
    sections: [
      makeSection({
        id: "usage",
        title: "Usage error",
        status: "unavailable",
        source: "lp-obs",
        backend: "local",
        summary: message,
        freshness: freshness("unavailable", "The command could not run because invocation parsing failed."),
        warnings: [diagnostic("USAGE_ERROR", message)],
        errors: [],
        data: null,
      }),
    ],
    data: null,
    warnings: [diagnostic("USAGE_ERROR", message)],
    freshness: freshness("unavailable", "The command did not execute because configuration was invalid."),
    hasUsageOrConfigError: true,
  });
}

export async function executeCli(argv: string[], now = new Date()): Promise<CliExecution> {
  let invocation: ParsedInvocation | null = null;

  try {
    invocation = parseFlags(argv);
    const spec = getCommandSpec(invocation.commandPath);

    if (!spec) {
      throw new Error(renderUsage());
    }

    let result: CommandResult;
    if (spec.family === "doctor" && spec.subcommand === "contract") {
      result = await executeDoctorContract(invocation, now);
    } else if (spec.family === "doctor" && spec.subcommand === "profile") {
      result = await executeDoctorProfile(invocation, now);
    } else if (spec.family === "report" && spec.subcommand === "infra") {
      result = await executeReport(invocation, now);
    } else {
      result = await executeProviderCommand(invocation, now);
    }

    return {
      result,
      output: formatResult(result, invocation.flags.format),
      exitCode: result.exit.code,
    };
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    const result = usageErrorResult(invocation, message, now);
    return {
      result,
      output: formatResult(result, invocation?.flags.format ?? "json"),
      exitCode: result.exit.code,
    };
  }
}
