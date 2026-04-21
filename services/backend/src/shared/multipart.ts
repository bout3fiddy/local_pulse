/**
 * Shared multipart upload parser.
 *
 * Previously each upload route (poster media edit, draft media, user
 * avatar) had its own copy of "reject non-multipart / pluck a File / map
 * string flags to booleans" code. The field-name conventions drifted —
 * edit accepted `file` or `upload`, drafts only accepted `file` — which
 * is exactly the class of bug the WP-02 consolidation removes.
 *
 * Callers declare the form field names they want to pluck a `File` from
 * (in priority order) plus which text fields to parse, and get back a
 * uniform `ParsedMediaMultipart` or a `MultipartParseError` with the
 * right HTTP status to echo.
 */

import type { Context } from "hono";

export interface MultipartFieldNames {
  /** Ordered list of form fields to look for the uploaded File in. The
   * first field that resolves to a `File` wins. */
  readonly fileFields: readonly string[];
}

export interface ParsedMediaMultipart {
  readonly ok: true;
  readonly file: File;
  readonly fields: Record<string, unknown>;
}

export interface MultipartParseError {
  readonly ok: false;
  readonly status: 400 | 415;
  readonly detail: string;
}

/**
 * Parse a multipart/form-data request into a validated `File` + the raw
 * field bag. Caller handles any type-specific coercion (media_type,
 * sort_order, etc.) against the returned `fields` record.
 */
export async function parseMediaMultipart(
  c: Context,
  opts: MultipartFieldNames,
): Promise<ParsedMediaMultipart | MultipartParseError> {
  const contentType = c.req.header("content-type") ?? "";
  if (!contentType.toLowerCase().includes("multipart/form-data")) {
    return { ok: false, status: 415, detail: "Expected multipart/form-data" };
  }

  let form: Record<string, unknown>;
  try {
    form = (await c.req.parseBody({ all: false })) as Record<string, unknown>;
  } catch (err) {
    return {
      ok: false,
      status: 400,
      detail: `Failed to read multipart body: ${(err as Error).message}`,
    };
  }

  let file: File | null = null;
  for (const name of opts.fileFields) {
    const candidate = form[name];
    if (candidate instanceof File) {
      file = candidate;
      break;
    }
  }
  if (!file) {
    return { ok: false, status: 400, detail: "Missing file in upload" };
  }

  return { ok: true, file, fields: form };
}

/**
 * Coerce "truthy" multipart flags to a boolean. Multipart string values
 * come through as `"true"` / `"1"`; raw JS bodies (tests) may send the
 * underlying boolean or number.
 */
export function isTruthyFlag(value: unknown): boolean {
  return (
    value === true ||
    value === "true" ||
    value === "1" ||
    value === 1
  );
}
