export const CLI_SCHEMA_VERSION = "1.0.0";

export type OutputFormat = "json" | "text";
export type CompareMode = "none" | "previous";
export type DepthMode = "summary" | "standard" | "deep";
export type BackendMode = "auto" | "cli" | "api" | "bun-sql" | "dashboard";
export type TopLevelCommand =
  | "doctor"
  | "report"
  | "railway"
  | "cloudflare"
  | "postgres"
  | "sentry";

export interface FlagSpec {
  name: string;
  type: "string" | "boolean";
  summary: string;
  example?: string;
  required?: boolean;
  defaultValue?: string | boolean;
}

export interface CommandLeafSpec {
  summary: string;
  status: "implemented" | "stub";
}

export interface CommandFamilySpec {
  summary: string;
  subcommands: Record<string, CommandLeafSpec>;
}

export const OUTPUT_FORMATS: readonly OutputFormat[] = ["json", "text"];
export const COMPARE_MODES: readonly CompareMode[] = ["none", "previous"];
export const DEPTH_MODES: readonly DepthMode[] = ["summary", "standard", "deep"];
export const BACKEND_MODES: readonly BackendMode[] = [
  "auto",
  "cli",
  "api",
  "bun-sql",
  "dashboard",
];

export const GLOBAL_FLAGS: readonly FlagSpec[] = [
  {
    name: "--profile",
    type: "string",
    summary: "Profile name under tools/lp-obs/profiles/<name>.json",
    defaultValue: "production",
    example: "--profile production",
  },
  {
    name: "--last",
    type: "string",
    summary: "Complete trailing window duration such as 5h, 24h, 7d, or 4w",
    example: "--last 5h",
  },
  {
    name: "--since",
    type: "string",
    summary: "Explicit inclusive ISO-8601 start timestamp",
    example: "--since 2026-03-01T00:00:00Z",
  },
  {
    name: "--until",
    type: "string",
    summary: "Explicit exclusive ISO-8601 end timestamp",
    example: "--until 2026-03-08T00:00:00Z",
  },
  {
    name: "--compare",
    type: "string",
    summary: "Comparison mode. Supported values: none, previous",
    defaultValue: "none",
    example: "--compare previous",
  },
  {
    name: "--depth",
    type: "string",
    summary: "Result verbosity. Supported values: summary, standard, deep",
    defaultValue: "standard",
    example: "--depth deep",
  },
  {
    name: "--format",
    type: "string",
    summary: "Output format. Supported values: json, text",
    defaultValue: "json",
    example: "--format json",
  },
  {
    name: "--timeout",
    type: "string",
    summary: "Per-provider timeout in seconds",
    defaultValue: "30",
    example: "--timeout 45",
  },
  {
    name: "--strict",
    type: "boolean",
    summary: "Upgrade partial results into a hard failure exit code",
    defaultValue: false,
  },
  {
    name: "--backend",
    type: "string",
    summary: "Backend policy. Supported values: auto, cli, api, bun-sql, dashboard",
    defaultValue: "auto",
    example: "--backend auto",
  },
  {
    name: "--poster-id",
    type: "string",
    summary: "Workflow-log target poster id. Only used by postgres workflow-log.",
    example: "--poster-id 93643e58-5a3c-4a7e-be85-b158737b9486",
  },
  {
    name: "--lineage-id",
    type: "string",
    summary: "Workflow-log target lineage id. Only used by postgres workflow-log.",
    example: "--lineage-id e0a49b52-0135-4b34-8cdb-6b66773628cc",
  },
];

export const COMMAND_TREE: Record<TopLevelCommand, CommandFamilySpec> = {
  doctor: {
    summary: "Validate lp-obs contract, profile health, and local prerequisites",
    subcommands: {
      contract: {
        summary: "Emit the typed contract and exit-code policy",
        status: "implemented",
      },
      profile: {
        summary: "Validate the selected profile and surface missing env-backed fields",
        status: "implemented",
      },
    },
  },
  report: {
    summary: "High-level observability reports that orchestrate provider sections",
    subcommands: {
      infra: {
        summary: "Broad production infrastructure report with section-level availability",
        status: "implemented",
      },
    },
  },
  railway: {
    summary: "Railway provider drill-down commands",
    subcommands: {
      health: {
        summary: "Service health and project/environment status",
        status: "implemented",
      },
      deploys: {
        summary: "Deployment history and correlation helpers",
        status: "implemented",
      },
      logs: {
        summary: "Normalized structured log fetch",
        status: "implemented",
      },
      variables: {
        summary: "Variable inventory and render-state inspection",
        status: "implemented",
      },
    },
  },
  cloudflare: {
    summary: "Cloudflare traffic, status, and edge-error commands",
    subcommands: {
      traffic: {
        summary: "Request volume and status-code distribution",
        status: "implemented",
      },
      "edge-errors": {
        summary: "Path-level edge error breakdown",
        status: "implemented",
      },
    },
  },
  postgres: {
    summary: "Postgres validation and event-inventory commands",
    subcommands: {
      validate: {
        summary: "Validate the resolved DB target against core Local Pulse tables",
        status: "implemented",
      },
      freshness: {
        summary: "Freshness checks for event inventory and relational data",
        status: "implemented",
      },
      events: {
        summary: "Event inventory and recent activity queries",
        status: "implemented",
      },
      "workflow-log": {
        summary: "Build an on-demand durable enrichment workflow log from Postgres",
        status: "implemented",
      },
    },
  },
  sentry: {
    summary: "Sentry counts, issues, tags, and release commands",
    subcommands: {
      counts: {
        summary: "Event and issue count summaries",
        status: "implemented",
      },
      issues: {
        summary: "Issue lists and issue drill-down",
        status: "implemented",
      },
      tags: {
        summary: "Tag distribution queries for issue or project scope",
        status: "implemented",
      },
      releases: {
        summary: "Release correlation and deploy lookup",
        status: "implemented",
      },
    },
  },
};

export function isOutputFormat(value: string): value is OutputFormat {
  return OUTPUT_FORMATS.includes(value as OutputFormat);
}

export function isCompareMode(value: string): value is CompareMode {
  return COMPARE_MODES.includes(value as CompareMode);
}

export function isDepthMode(value: string): value is DepthMode {
  return DEPTH_MODES.includes(value as DepthMode);
}

export function isBackendMode(value: string): value is BackendMode {
  return BACKEND_MODES.includes(value as BackendMode);
}
