/**
 * Shared HTTP error envelope helpers. Port of
 * `public_runtime/api/error_responses.py`.
 *
 * Keeps the backend body shape compatible with the Python routes: simple
 * `{ detail: string }` for unstructured errors and `{ detail: { code, details } }`
 * for structured ones. See `libs/api-contracts/src/error/http-envelope.ts`.
 */

import { HTTPException } from "hono/http-exception";

export interface SimpleErrorBody {
  readonly detail: string;
}

export interface StructuredDetail {
  readonly code: string;
  readonly details?: Record<string, unknown>;
}

export interface StructuredErrorBody {
  readonly detail: StructuredDetail;
}

export type ErrorBody = SimpleErrorBody | StructuredErrorBody;

/** Build a `{ detail: "..." }` body. */
export function simpleError(detail: string): SimpleErrorBody {
  return { detail };
}

/** Build a `{ detail: { code, details? } }` body. */
export function structuredError(
  code: string,
  details?: Record<string, unknown>,
): StructuredErrorBody {
  return { detail: details === undefined ? { code } : { code, details } };
}

/**
 * Raise a Hono HTTPException with a Python-compatible JSON body. Callers
 * should prefer this over manually building `new Response(...)` so the body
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
