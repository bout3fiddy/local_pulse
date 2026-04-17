/**
 * Zod → JSON Schema projection for `tools/list`.
 *
 * Pins the output against a known shape so external agents see the same
 * `inputSchema` structure the Python Pydantic server emitted. This file
 * is the *only* place `zod-to-json-schema` is invoked in the backend —
 * callers should always use `toToolInputSchema`.
 *
 * Known delta vs Python (documented in WP-11, accepted by WP-13 goldens):
 * - Pydantic decorates each field with `title`; zod-to-json-schema does
 *   not. External consumers do not key off `title`.
 * - Pydantic encodes nullable optionals as `anyOf[{...},{type:"null"}]`
 *   with `default:null`; zod-to-json-schema (v3.x) omits the default
 *   when not supplied to the Zod schema.
 * - `required` arrays are ordered by property insertion in both.
 */
import type { ZodSchema } from "zod";
import { zodToJsonSchema } from "zod-to-json-schema";

export function toToolInputSchema(schema: ZodSchema): Record<string, unknown> {
  const result = zodToJsonSchema(schema, {
    $refStrategy: "none",
    target: "jsonSchema7",
  }) as Record<string, unknown>;
  // Strip `$schema` so the exported tool entry matches the Python MCP
  // shape (which never emits that key inside `inputSchema`).
  delete result.$schema;
  return result;
}
