import { EXIT_CODES, type ExitClassification, getExitSummary } from "./exit-codes";

export type FreshnessStatus = "fresh" | "stale" | "unknown" | "unavailable";
export type SectionStatus = "ok" | "partial" | "unavailable";

export interface Diagnostic {
  code: string;
  summary: string;
  detail?: string;
  retryable?: boolean;
  source?: string;
}

export interface FreshnessInfo {
  status: FreshnessStatus;
  observedAt: string | null;
  maxAgeSeconds: number | null;
  summary: string;
}

export interface ResultEnvelope {
  available: boolean;
  freshness: FreshnessInfo;
  warnings: Diagnostic[];
  errors: Diagnostic[];
}

export interface SectionResult<TData = Record<string, unknown> | null> extends ResultEnvelope {
  id: string;
  title: string;
  status: SectionStatus;
  source: string;
  backend: string;
  summary: string;
  data: TData;
}

export type SectionInput<TData = Record<string, unknown> | null> = Omit<
  SectionResult<TData>,
  "available"
>;

export interface CommandContextSummary {
  schemaVersion: string;
  commandPath: string[];
  invokedAt: string;
  profile: {
    name: string;
    source: "file";
    path: string;
    timezone: string;
  };
  window: {
    start: string | null;
    end: string | null;
    timezone: string;
    label: string | null;
    strategy: "complete" | "explicit" | "not-applicable";
    compareMode: "none" | "previous";
    compareWindow: {
      start: string;
      end: string;
      label: string;
    } | null;
  };
  options: {
    format: string;
    timeoutSeconds: number;
    depth: string;
    strict: boolean;
    backend: string;
    posterId?: string | null;
    lineageId?: string | null;
  };
}

export interface CommandResult<TData = Record<string, unknown> | null> extends ResultEnvelope {
  kind: "doctor" | "report" | "provider";
  exit: {
    code: number;
    classification: ExitClassification;
    summary: string;
  };
  context: CommandContextSummary;
  summary: string;
  sections: SectionResult[];
  data: TData;
}

export function diagnostic(code: string, summary: string, detail?: string): Diagnostic {
  return { code, summary, detail };
}

export function freshness(
  status: FreshnessStatus,
  summary: string,
  overrides: Partial<Omit<FreshnessInfo, "status" | "summary">> = {},
): FreshnessInfo {
  return {
    status,
    summary,
    observedAt: overrides.observedAt ?? null,
    maxAgeSeconds: overrides.maxAgeSeconds ?? null,
  };
}

export function makeSection<TData>(input: SectionInput<TData>): SectionResult<TData> {
  return {
    ...input,
    available: input.status !== "unavailable",
  };
}

export function classifyExecution(
  sections: SectionResult[],
  hasUsageOrConfigError: boolean,
  strict: boolean,
): ExitClassification {
  if (hasUsageOrConfigError) {
    return "usageOrConfig";
  }

  if (sections.some((section) => section.errors.length > 0 && section.status !== "unavailable")) {
    return "hardFailure";
  }

  const hasUnavailableOrWarnings = sections.some(
    (section) => section.status !== "ok" || section.warnings.length > 0 || section.errors.length > 0,
  );

  if (hasUnavailableOrWarnings) {
    return strict ? "hardFailure" : "partial";
  }

  return "success";
}

export function buildCommandResult<TData>(input: {
  kind: CommandResult["kind"];
  context: CommandContextSummary;
  summary: string;
  sections: SectionResult[];
  data: TData;
  warnings?: Diagnostic[];
  errors?: Diagnostic[];
  freshness: FreshnessInfo;
  hasUsageOrConfigError?: boolean;
}): CommandResult<TData> {
  const classification = classifyExecution(
    input.sections,
    input.hasUsageOrConfigError ?? false,
    input.context.options.strict,
  );

  const code = EXIT_CODES[classification];

  return {
    kind: input.kind,
    context: input.context,
    summary: input.summary,
    sections: input.sections,
    data: input.data,
    warnings: input.warnings ?? [],
    errors: input.errors ?? [],
    freshness: input.freshness,
    available: input.sections.some((section) => section.available),
    exit: {
      code,
      classification,
      summary: getExitSummary(classification),
    },
  };
}

function isDiagnostic(value: unknown): value is Diagnostic {
  if (!value || typeof value !== "object") {
    return false;
  }

  const record = value as Record<string, unknown>;
  return typeof record.code === "string" && typeof record.summary === "string";
}

function isFreshnessInfo(value: unknown): value is FreshnessInfo {
  if (!value || typeof value !== "object") {
    return false;
  }

  const record = value as Record<string, unknown>;
  return (
    typeof record.status === "string" &&
    typeof record.summary === "string" &&
    ("observedAt" in record) &&
    ("maxAgeSeconds" in record)
  );
}

function isSectionResult(value: unknown): value is SectionResult {
  if (!value || typeof value !== "object") {
    return false;
  }

  const record = value as Record<string, unknown>;
  return (
    typeof record.id === "string" &&
    typeof record.title === "string" &&
    typeof record.status === "string" &&
    typeof record.source === "string" &&
    typeof record.backend === "string" &&
    typeof record.summary === "string" &&
    typeof record.available === "boolean" &&
    Array.isArray(record.warnings) &&
    Array.isArray(record.errors) &&
    record.warnings.every(isDiagnostic) &&
    record.errors.every(isDiagnostic) &&
    isFreshnessInfo(record.freshness)
  );
}

export function assertCommandResult(value: unknown): asserts value is CommandResult {
  if (!value || typeof value !== "object") {
    throw new Error("Command result must be an object");
  }

  const record = value as Record<string, unknown>;
  if (
    typeof record.kind !== "string" ||
    typeof record.summary !== "string" ||
    typeof record.available !== "boolean" ||
    !Array.isArray(record.sections) ||
    !record.sections.every(isSectionResult)
  ) {
    throw new Error("Command result shape is invalid");
  }

  if (!Array.isArray(record.warnings) || !record.warnings.every(isDiagnostic)) {
    throw new Error("Command warnings are invalid");
  }

  if (!Array.isArray(record.errors) || !record.errors.every(isDiagnostic)) {
    throw new Error("Command errors are invalid");
  }

  if (!isFreshnessInfo(record.freshness)) {
    throw new Error("Command freshness is invalid");
  }

  const exit = record.exit as Record<string, unknown> | undefined;
  if (
    !exit ||
    typeof exit.code !== "number" ||
    typeof exit.classification !== "string" ||
    typeof exit.summary !== "string"
  ) {
    throw new Error("Command exit metadata is invalid");
  }

  const context = record.context as Record<string, unknown> | undefined;
  if (!context || !Array.isArray(context.commandPath)) {
    throw new Error("Command context is invalid");
  }
}
