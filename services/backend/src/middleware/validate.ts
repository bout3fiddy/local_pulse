/**
 * Zod validation middleware producing FastAPI-compatible 422 bodies.
 *
 * FastAPI emits:
 *   { "detail": [{ "loc": ["body", "field"], "msg": "...", "type": "..." , "input": ... }] }
 *
 * Each Zod issue is translated so the backend drops in behind the existing
 * Python routes without breaking clients that key on `detail[].loc`.
 */

import type { Context, MiddlewareHandler } from "hono";
import type { ZodSchema, ZodIssue } from "zod";

type Source = "body" | "query" | "path";

const ZOD_TO_FASTAPI_TYPE: Record<string, string> = {
  invalid_type: "type_error",
  invalid_literal: "value_error",
  custom: "value_error",
  invalid_union: "value_error",
  invalid_union_discriminator: "value_error",
  invalid_enum_value: "type_error.enum",
  unrecognized_keys: "value_error.extra",
  invalid_arguments: "type_error",
  invalid_return_type: "type_error",
  invalid_date: "value_error.date",
  invalid_string: "value_error.str",
  too_small: "value_error.any_str.min_length",
  too_big: "value_error.any_str.max_length",
  invalid_intersection_types: "value_error",
  not_multiple_of: "value_error.number.not_multiple",
  not_finite: "value_error.number.not_finite",
};

function mapIssueType(issue: ZodIssue): string {
  return ZOD_TO_FASTAPI_TYPE[issue.code] ?? `value_error.${issue.code}`;
}

export interface FastApiValidationDetail {
  readonly loc: readonly (string | number)[];
  readonly msg: string;
  readonly type: string;
  readonly input?: unknown;
}

export function zodIssuesToFastApiDetail(
  issues: readonly ZodIssue[],
  source: Source,
  input: unknown,
): FastApiValidationDetail[] {
  return issues.map((issue) => ({
    loc: [source, ...issue.path],
    msg: issue.message,
    type: mapIssueType(issue),
    input,
  }));
}

function respondWith422(
  c: Context,
  source: Source,
  issues: readonly ZodIssue[],
  input: unknown,
): Response {
  const detail = zodIssuesToFastApiDetail(issues, source, input);
  return c.json({ detail }, 422);
}

async function parseJsonSafely(c: Context): Promise<unknown> {
  try {
    return await c.req.json();
  } catch {
    return undefined;
  }
}

type VariableKey = "validatedBody" | "validatedQuery" | "validatedParams";

function makeMiddleware<TSchema extends ZodSchema>(
  schema: TSchema,
  source: Source,
  variableKey: VariableKey,
  getInput: (c: Context) => Promise<unknown> | unknown,
): MiddlewareHandler {
  return async (c, next) => {
    const input = await getInput(c);
    const result = schema.safeParse(input);
    if (!result.success) {
      return respondWith422(c, source, result.error.issues, input);
    }
    c.set(variableKey, result.data);
    await next();
  };
}

export function validateBody<TSchema extends ZodSchema>(
  schema: TSchema,
): MiddlewareHandler {
  return makeMiddleware(schema, "body", "validatedBody", (c) =>
    parseJsonSafely(c),
  );
}

export function validateQuery<TSchema extends ZodSchema>(
  schema: TSchema,
): MiddlewareHandler {
  return makeMiddleware(schema, "query", "validatedQuery", (c) =>
    Object.fromEntries(new URL(c.req.url).searchParams.entries()),
  );
}

export function validateParams<TSchema extends ZodSchema>(
  schema: TSchema,
): MiddlewareHandler {
  return makeMiddleware(schema, "path", "validatedParams", (c) =>
    c.req.param(),
  );
}

/** Keys that `validate*` middleware set on `c.var`. Re-exported for typing. */
export type ValidationContextVars = {
  validatedBody: unknown;
  validatedQuery: unknown;
  validatedParams: unknown;
};
