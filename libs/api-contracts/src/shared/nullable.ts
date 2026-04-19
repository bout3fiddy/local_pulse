/**
 * PATCH null-vs-missing helpers.
 *
 * `nullableOptional(schema)` marks a field as:
 *   - absent ({})           → "no-op, leave unchanged"
 *   - present & null        → "clear this field"
 *   - present & valid value → "set to new value"
 *
 * Used on every PATCH body schema (events, entities, drafts, profile) so
 * the wire contract encodes intent explicitly instead of relying on
 * `undefined`-collapses-to-null heuristics.
 */
import { z } from "zod";

export function nullableOptional<T extends z.ZodTypeAny>(schema: T) {
  return z.union([schema, z.null()]).optional();
}
