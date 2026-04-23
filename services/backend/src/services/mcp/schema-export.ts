/**
 * Zod → JSON Schema projection for `tools/list` input and output shapes.
 *
 * Pins the JSON-Schema shape external MCP agents see for both
 * `inputSchema` and `outputSchema`. This file is the only place
 * `zod-to-json-schema` is invoked in the backend — callers should always
 * use `toToolJsonSchema`. `$schema` is stripped so the output matches
 * the MCP wire contract (which never emits that key inside the advertised
 * schemas). The conversion applies no direction-specific options, so the
 * same helper is safe for request inputs and response outputs.
 */
import type { ZodSchema } from "zod";
import { zodToJsonSchema } from "zod-to-json-schema";

export function toToolJsonSchema(schema: ZodSchema): Record<string, unknown> {
  const result = zodToJsonSchema(schema, {
    $refStrategy: "none",
    target: "jsonSchema7",
  }) as Record<string, unknown>;
  delete result.$schema;
  return result;
}
