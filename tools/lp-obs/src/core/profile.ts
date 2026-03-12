import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

export type EnvRef = string | string[];
export type SslMode = "disable" | "prefer" | "require" | "verify-ca" | "verify-full";

export interface HealthCheckProfile {
  id: string;
  label: string;
  url: string;
  expectedStatus: number;
}

export interface RailwayProfile {
  projectName: string;
  environmentName: string;
  defaultServices: string[];
  healthcheckServices: string[];
  databaseServiceName: string;
  apiTokenEnv: EnvRef;
}

export interface CloudflareProfile {
  apiTokenEnv: EnvRef;
  accountIdEnv: EnvRef;
  zoneIdEnv: EnvRef;
  primaryDataset: string;
}

export interface PostgresProfile {
  databaseUrlEnv: EnvRef;
  validationTables: string[];
  bridgeProvider: "railway";
  bridgeServiceName: string;
  applicationName: string;
  sslMode: SslMode;
  connectTimeoutSeconds: number;
}

export interface SentryProfile {
  apiBaseUrlEnv: EnvRef;
  fallbackApiBaseUrl: string;
  orgSlugEnv: EnvRef;
  projectSlugEnv: EnvRef;
  environment: string;
  apiTokenEnv: EnvRef;
  topIssuesLimit: number;
}

export interface ProfileDefaults {
  format: "json" | "text";
  timeoutSeconds: number;
  strict: boolean;
  compare: "none" | "previous";
  depth: "summary" | "standard" | "deep";
  backend: "auto" | "cli" | "api" | "bun-sql" | "dashboard";
}

export interface ProfileConfig {
  schemaVersion: string;
  name: string;
  description: string;
  timezone: string;
  defaults: ProfileDefaults;
  railway: RailwayProfile;
  cloudflare: CloudflareProfile;
  postgres: PostgresProfile;
  sentry: SentryProfile;
  healthChecks: HealthCheckProfile[];
}

export interface MissingEnvRef {
  key: string;
  candidates: string[];
}

export interface ResolvedProfile {
  config: ProfileConfig;
  path: string;
  source: "file";
  missingEnvRefs: MissingEnvRef[];
  resolvedEnv: Record<string, string>;
}

const PROFILE_DIR = path.resolve(fileURLToPath(new URL("../../profiles/", import.meta.url)));

function asArray(ref: EnvRef): string[] {
  return Array.isArray(ref) ? ref : [ref];
}

function resolveEnvRef(ref: EnvRef, env: NodeJS.ProcessEnv): string | undefined {
  for (const candidate of asArray(ref)) {
    const value = env[candidate];
    if (typeof value === "string" && value.length > 0) {
      return value;
    }
  }

  return undefined;
}

function assertString(value: unknown, label: string): string {
  if (typeof value !== "string" || value.length === 0) {
    throw new Error(`${label} must be a non-empty string`);
  }

  return value;
}

function assertStringArray(value: unknown, label: string): string[] {
  if (!Array.isArray(value) || value.some((entry) => typeof entry !== "string" || entry.length === 0)) {
    throw new Error(`${label} must be a non-empty string array`);
  }

  return value as string[];
}

function assertBoolean(value: unknown, label: string): boolean {
  if (typeof value !== "boolean") {
    throw new Error(`${label} must be a boolean`);
  }

  return value;
}

function assertNumber(value: unknown, label: string): number {
  if (typeof value !== "number" || Number.isNaN(value)) {
    throw new Error(`${label} must be a number`);
  }

  return value;
}

function assertEnvRef(value: unknown, label: string): EnvRef {
  if (typeof value === "string" && value.length > 0) {
    return value;
  }

  if (
    Array.isArray(value) &&
    value.length > 0 &&
    value.every((entry) => typeof entry === "string" && entry.length > 0)
  ) {
    return value as string[];
  }

  throw new Error(`${label} must be a string or string array`);
}

function assertSection(value: unknown, label: string): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error(`${label} must be present`);
  }

  return value as Record<string, unknown>;
}

function validateProfile(raw: unknown): ProfileConfig {
  if (!raw || typeof raw !== "object") {
    throw new Error("Profile payload must be an object");
  }

  const record = raw as Record<string, unknown>;
  const defaults = assertSection(record.defaults, "defaults");
  if (!Array.isArray(record.healthChecks)) {
    throw new Error("healthChecks must be an array");
  }

  const railway = assertSection(record.railway, "railway");
  const cloudflare = assertSection(record.cloudflare, "cloudflare");
  const postgres = assertSection(record.postgres, "postgres");
  const sentry = assertSection(record.sentry, "sentry");
  const healthChecks = record.healthChecks as Array<Record<string, unknown>>;

  return {
    schemaVersion: assertString(record.schemaVersion, "schemaVersion"),
    name: assertString(record.name, "name"),
    description: assertString(record.description, "description"),
    timezone: assertString(record.timezone, "timezone"),
    defaults: {
      format: assertString(defaults.format, "defaults.format") as ProfileDefaults["format"],
      timeoutSeconds: assertNumber(defaults.timeoutSeconds, "defaults.timeoutSeconds"),
      strict: assertBoolean(defaults.strict, "defaults.strict"),
      compare: assertString(defaults.compare, "defaults.compare") as ProfileDefaults["compare"],
      depth: assertString(defaults.depth, "defaults.depth") as ProfileDefaults["depth"],
      backend: assertString(defaults.backend, "defaults.backend") as ProfileDefaults["backend"],
    },
    railway: {
      projectName: assertString(railway.projectName, "railway.projectName"),
      environmentName: assertString(railway.environmentName, "railway.environmentName"),
      defaultServices: assertStringArray(railway.defaultServices, "railway.defaultServices"),
      healthcheckServices: assertStringArray(railway.healthcheckServices, "railway.healthcheckServices"),
      databaseServiceName: assertString(railway.databaseServiceName, "railway.databaseServiceName"),
      apiTokenEnv: assertEnvRef(railway.apiTokenEnv, "railway.apiTokenEnv"),
    },
    cloudflare: {
      apiTokenEnv: assertEnvRef(cloudflare.apiTokenEnv, "cloudflare.apiTokenEnv"),
      accountIdEnv: assertEnvRef(cloudflare.accountIdEnv, "cloudflare.accountIdEnv"),
      zoneIdEnv: assertEnvRef(cloudflare.zoneIdEnv, "cloudflare.zoneIdEnv"),
      primaryDataset: assertString(cloudflare.primaryDataset, "cloudflare.primaryDataset"),
    },
    postgres: {
      databaseUrlEnv: assertEnvRef(postgres.databaseUrlEnv, "postgres.databaseUrlEnv"),
      validationTables: assertStringArray(postgres.validationTables, "postgres.validationTables"),
      bridgeProvider: assertString(postgres.bridgeProvider, "postgres.bridgeProvider") as "railway",
      bridgeServiceName: assertString(postgres.bridgeServiceName, "postgres.bridgeServiceName"),
      applicationName: assertString(postgres.applicationName, "postgres.applicationName"),
      sslMode: assertString(postgres.sslMode, "postgres.sslMode") as SslMode,
      connectTimeoutSeconds: assertNumber(
        postgres.connectTimeoutSeconds,
        "postgres.connectTimeoutSeconds",
      ),
    },
    sentry: {
      apiBaseUrlEnv: assertEnvRef(sentry.apiBaseUrlEnv, "sentry.apiBaseUrlEnv"),
      fallbackApiBaseUrl: assertString(sentry.fallbackApiBaseUrl, "sentry.fallbackApiBaseUrl"),
      orgSlugEnv: assertEnvRef(sentry.orgSlugEnv, "sentry.orgSlugEnv"),
      projectSlugEnv: assertEnvRef(sentry.projectSlugEnv, "sentry.projectSlugEnv"),
      environment: assertString(sentry.environment, "sentry.environment"),
      apiTokenEnv: assertEnvRef(sentry.apiTokenEnv, "sentry.apiTokenEnv"),
      topIssuesLimit: assertNumber(sentry.topIssuesLimit, "sentry.topIssuesLimit"),
    },
    healthChecks: healthChecks.map((check, index) => ({
      id: assertString(check.id, `healthChecks[${index}].id`),
      label: assertString(check.label, `healthChecks[${index}].label`),
      url: assertString(check.url, `healthChecks[${index}].url`),
      expectedStatus: assertNumber(check.expectedStatus, `healthChecks[${index}].expectedStatus`),
    })),
  };
}

export async function loadProfile(
  name: string,
  env: NodeJS.ProcessEnv = process.env,
): Promise<ResolvedProfile> {
  const profilePath = path.join(PROFILE_DIR, `${name}.json`);
  const raw = await readFile(profilePath, "utf8");
  const parsed = validateProfile(JSON.parse(raw));

  const envRefs: Array<[string, EnvRef]> = [
    ["railway.apiToken", parsed.railway.apiTokenEnv],
    ["cloudflare.apiToken", parsed.cloudflare.apiTokenEnv],
    ["cloudflare.accountId", parsed.cloudflare.accountIdEnv],
    ["cloudflare.zoneId", parsed.cloudflare.zoneIdEnv],
    ["postgres.databaseUrl", parsed.postgres.databaseUrlEnv],
    ["sentry.apiBaseUrl", parsed.sentry.apiBaseUrlEnv],
    ["sentry.orgSlug", parsed.sentry.orgSlugEnv],
    ["sentry.projectSlug", parsed.sentry.projectSlugEnv],
    ["sentry.apiToken", parsed.sentry.apiTokenEnv],
  ];

  const missingEnvRefs: MissingEnvRef[] = [];
  const resolvedEnv: Record<string, string> = {};

  for (const [key, ref] of envRefs) {
    const value = resolveEnvRef(ref, env);
    if (value) {
      resolvedEnv[key] = value;
      continue;
    }

    missingEnvRefs.push({
      key,
      candidates: asArray(ref),
    });
  }

  return {
    config: parsed,
    path: profilePath,
    source: "file",
    missingEnvRefs,
    resolvedEnv,
  };
}
