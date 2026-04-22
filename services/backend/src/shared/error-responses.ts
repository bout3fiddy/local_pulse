/**
 * Shared HTTP error envelope helpers.
 *
 * Every 4xx/5xx response body emitted by the backend is built here so the
 * wire shape stays uniform. See `libs/api-contracts/src/error/http-envelope.ts`
 * for the canonical schema.
 *
 *   simpleError("not found")          → { detail: "not found" }
 *   structuredError("conflict")       → { detail: { code: "conflict" } }
 *   validationError(zodError.issues)  → { detail: "validation failed",
 *                                         validation_issues: [...] }
 *   codedError("Device pairing pending", "authorization_pending")
 *                                     → { detail: "Device pairing pending",
 *                                         code: "authorization_pending" }
 *
 * Drift test: `services/backend/src/shared/error-responses.drift.test.ts`
 * forbids `{ detail: ... }` / `{ error: ... }` literals in route and
 * middleware files.
 */

import { HTTPException } from "hono/http-exception";
import type { ZodIssue } from "zod";

export interface SimpleErrorBody {
  readonly detail: string;
  readonly code?: string;
  readonly validation_issues?: readonly Record<string, unknown>[];
  readonly hint?: string;
}

export interface StructuredDetail {
  readonly code: string;
  readonly details?: Record<string, unknown>;
}

export interface StructuredErrorBody {
  readonly detail: StructuredDetail;
  readonly code?: string;
}

export type ErrorBody = SimpleErrorBody | StructuredErrorBody;

/** Build a `{ detail: "..." }` body. */
export function simpleError(detail: string): SimpleErrorBody {
  return { detail };
}

/**
 * Build a `{ detail, code }` body — `detail` stays a human-readable
 * string while `code` carries a stable machine identifier so callers can
 * dispatch without parsing text. Used by the RFC 8628 device-flow poller.
 * Arg order matches `simpleError(detail)`.
 */
export function codedError(detail: string, code: string): SimpleErrorBody {
  return { detail, code };
}

/**
 * Build a 422 validation envelope. `detail` is a string (per the contract)
 * with the issue array attached via `validation_issues`. Accepts either raw
 * Zod issues (spread through) or already-mapped per-field records (e.g. the
 * FastAPI-shaped `{loc, msg, type, input}` produced by the validate
 * middleware). Optional `hint` rides alongside for LLM-callable routes.
 */
export function validationError(
  issues: readonly ZodIssue[] | readonly Record<string, unknown>[],
  opts: { detail?: string; hint?: string } = {},
): SimpleErrorBody {
  const { detail = "Request validation failed", hint } = opts;
  return {
    detail,
    validation_issues: issues.map((issue) => ({
      ...issue,
    })) as readonly Record<string, unknown>[],
    ...(hint !== undefined ? { hint } : {}),
  };
}

/** Build a `{ detail: { code, details? } }` body. */
export function structuredError(
  code: string,
  details?: Record<string, unknown>,
): StructuredErrorBody {
  return { detail: details === undefined ? { code } : { code, details } };
}

/**
 * Raise a Hono HTTPException with a standard error body. Callers should
 * prefer this over manually building `new Response(...)` so the body
 * shape stays uniform across handlers.
 */
export function raiseHttpError(
  status: number,
  body: ErrorBody,
): never {
  throw new HTTPException(status as 400, {
    res: new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json; charset=utf-8" },
    }),
  });
}
