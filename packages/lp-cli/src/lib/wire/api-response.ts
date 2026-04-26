import { ApiErrorEnvelopeSchema } from "@localpulse/api-contracts";

export type ApiResponseBody = Record<string, unknown> & {
  detail?: unknown;
  error?: unknown;
  code?: unknown;
  validation_issues?: unknown;
  bodySnippet?: unknown;
};

export class CliApiError extends Error {
  readonly httpStatus: number;
  readonly body?: ApiResponseBody;

  constructor(message: string, options: { httpStatus: number; body?: ApiResponseBody }) {
    super(message);
    this.name = "CliApiError";
    this.httpStatus = options.httpStatus;
    this.body = options.body;
  }
}

export function extractApiErrorMessage(payload: ApiResponseBody, fallback: string): string {
  // Canonical envelope (`ApiErrorEnvelopeSchema`): string `detail` plus
  // an optional `validation_issues` array for 422s. Render the Zod issue
  // list if present so CLI output mirrors the old Pydantic formatting.
  const envelope = ApiErrorEnvelopeSchema.safeParse(payload);
  if (envelope.success && typeof envelope.data.detail === "string") {
    const detail = envelope.data.detail;
    const issues = envelope.data.validation_issues;
    if (Array.isArray(issues) && issues.length > 0) {
      const formatted = formatPydanticErrors(issues);
      if (formatted) {
        return `${detail}:\n${formatted}`;
      }
    }
    return detail;
  }

  // Pre-envelope: a top-level `error` string. Kept so the CLI still
  // renders readable messages if a non-migrated route slips through.
  if (typeof payload.error === "string") {
    return payload.error;
  }

  // Structured detail — either the canonical `{code, details?}` shape or
  // the legacy Pydantic `{error?, message?, details: {errors: [...]}}`
  // shape used by publish/edit routes. We support both by walking the
  // fields in priority order.
  if (isPlainObject(payload.detail)) {
    const detail = payload.detail;
    const details = detail.details;
    if (isPlainObject(details) && Array.isArray(details.errors) && details.errors.length > 0) {
      const formatted = formatPydanticErrors(details.errors);
      if (formatted) {
        const header =
          typeof detail.message === "string"
            ? detail.message
            : typeof detail.code === "string"
              ? detail.code
              : "Validation failed";
        return `${header}:\n${formatted}`;
      }
    }
    if (typeof detail.message === "string") {
      return detail.message;
    }
    if (typeof detail.code === "string") {
      return detail.code;
    }
  }

  return fallback;
}

// Never adds "did you mean X?" suggestions — entity vocabulary is free-form
// (see root AGENTS.md "Critical guardrails").
export function formatPydanticErrors(errors: unknown[]): string | null {
  const lines: string[] = [];
  for (const raw of errors) {
    if (!isPlainObject(raw)) continue;
    const locPath = formatLoc(raw.loc);
    const type = typeof raw.type === "string" ? raw.type : "";
    const msg = typeof raw.msg === "string" ? raw.msg : "";
    const ctx = isPlainObject(raw.ctx) ? raw.ctx : undefined;

    lines.push(`  ${locPath}: ${describePydanticError(type, msg, ctx)}`);
  }
  return lines.length > 0 ? lines.join("\n") : null;
}

function describePydanticError(
  type: string,
  msg: string,
  ctx: Record<string, unknown> | undefined,
): string {
  switch (type) {
    case "extra_forbidden":
      return "unknown field (not accepted by the schema)";
    case "missing":
      return "missing required field";
    case "string_too_long": {
      const max = ctx?.max_length;
      return typeof max === "number"
        ? `string exceeds maximum length of ${max}`
        : "string exceeds maximum length";
    }
    case "string_too_short": {
      const min = ctx?.min_length;
      return typeof min === "number"
        ? `string shorter than minimum length of ${min}`
        : "string is empty or too short";
    }
    case "string_type":
      return "expected a string";
    case "int_parsing":
    case "int_type":
      return "expected an integer";
    case "float_parsing":
    case "float_type":
      return "expected a number";
    case "bool_parsing":
    case "bool_type":
      return "expected a boolean";
    case "list_type":
      return "expected an array";
    case "dict_type":
    case "model_type":
      return "expected an object";
    case "datetime_parsing":
    case "datetime_from_date_parsing":
      return "expected a valid ISO 8601 datetime";
    case "greater_than_equal": {
      const ge = ctx?.ge;
      return ge !== undefined ? `must be >= ${String(ge)}` : "value too low";
    }
    case "less_than_equal": {
      const le = ctx?.le;
      return le !== undefined ? `must be <= ${String(le)}` : "value too high";
    }
    case "too_long": {
      const max = ctx?.max_length;
      return typeof max === "number"
        ? `too many items (max ${max})`
        : "too many items";
    }
    case "value_error":
      return msg || "invalid value";
    default:
      return msg || (type ? `invalid (${type})` : "invalid");
  }
}

export function formatLoc(loc: unknown): string {
  if (!Array.isArray(loc) || loc.length === 0) return "(root)";
  let out = "";
  for (const segment of loc) {
    if (typeof segment === "number") {
      out += `[${segment}]`;
    } else {
      out += out.length === 0 ? String(segment) : `.${String(segment)}`;
    }
  }
  return out || "(root)";
}

export async function parseApiJsonBody(response: Response): Promise<ApiResponseBody> {
  const text = await response.text();
  if (!text.trim()) {
    return {};
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(text) as unknown;
  } catch {
    const bodySnippet = text.slice(0, 200);
    if (!response.ok) {
      throw new CliApiError("API returned a non-JSON error response", {
        httpStatus: response.status,
        body: bodySnippet ? { bodySnippet } : undefined,
      });
    }
    throw new Error("API returned a non-JSON response");
  }

  if (!isApiResponseBody(parsed)) {
    if (!response.ok) {
      throw new CliApiError("API returned a non-object error response", {
        httpStatus: response.status,
      });
    }
    throw new Error("API returned a non-object JSON response");
  }

  return parsed;
}

export function isApiResponseBody(value: unknown): value is ApiResponseBody {
  return isPlainObject(value);
}

/**
 * Read a backend `code` from a CliApiError body. Two wire shapes:
 *   - `{ detail: "string", code: "..." }`        (codedError)
 *   - `{ detail: { code: "...", details? } }`    (structuredError)
 */
export function readBackendCode(body: unknown): string | null {
  if (!isPlainObject(body)) return null;
  if (typeof body.code === "string") return body.code;
  if (isPlainObject(body.detail) && typeof body.detail.code === "string") {
    return body.detail.code;
  }
  return null;
}

/** Read the structured `details` payload from a CliApiError body. */
export function readBackendDetails(
  body: unknown,
): Record<string, unknown> | undefined {
  if (!isPlainObject(body) || !isPlainObject(body.detail)) return undefined;
  return isPlainObject(body.detail.details) ? body.detail.details : undefined;
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
