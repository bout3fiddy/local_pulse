/**
 * Zod → JSON Schema projection for `tools/list`.
 *
 * Pins the `inputSchema` shape external MCP agents see. This file is the
 * only place `zod-to-json-schema` is invoked in the backend — callers
 * should always use `toToolInputSchema`. `$schema` is stripped so the
 * output matches the MCP wire contract (which never emits that key
 * inside `inputSchema`).
 */
import type { ZodSchema } from "zod";
import { zodToJsonSchema } from "zod-to-json-schema";

export function toToolInputSchema(schema: ZodSchema): Record<string, unknown> {
  const result = zodToJsonSchema(schema, {
    $refStrategy: "none",
    target: "jsonSchema7",
  }) as Record<string, unknown>;
  delete result.$schema;
  return result;
}
