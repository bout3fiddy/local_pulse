/**
 * @localpulse/api-contracts/schema — JSON Schema projection of the Zod
 * source-of-truth schemas. Shared by the backend's
 * `/.well-known/localpulse/event-schema.json` route and the CLI's
 * `localpulse drafts schema` subcommand so both surfaces describe the
 * same shape from one helper.
 *
 * The bare projection is what the CLI emits by default — agents read it
 * to learn the structural contract before authoring an event JSON. The
 * backend layers `x-localpulse-audit` annotations on top in its own
 * route file; that audit layer is a backend concern, not part of the
 * schema projection.
 */

import type { ZodSchema } from "zod";
import { zodToJsonSchema } from "zod-to-json-schema";

import { EventInputObjectSchema } from "../drafts/event-input";

/**
 * Project a Zod schema into a JSON Schema (Draft 7) document with refs
 * inlined and the `$schema` declaration stripped. Direction-agnostic —
 * safe for input or output schemas.
 */
export function toJsonSchema(schema: ZodSchema): Record<string, unknown> {
  const result = zodToJsonSchema(schema, {
    $refStrategy: "none",
    target: "jsonSchema7",
  }) as Record<string, unknown>;
  delete result.$schema;
  return result;
}

/**
 * JSON Schema for the CLI input event payload (`EventInputObjectSchema`).
 * This is the schema that `localpulse drafts lint`,
 * `localpulse drafts create`, and `localpulse events publish` all parse
 * against, with the nested
 * `description: { intro, lineup_focus, experience_focus }` block.
 */
export function eventInputJsonSchema(): Record<string, unknown> {
  return toJsonSchema(EventInputObjectSchema);
}

/**
 * Walk a JSON Schema by a dotted-bracket path and return the schema
 * fragment at that path, or `null` if the path doesn't resolve.
 *
 * Path syntax matches the field paths in audit findings and Zod issue
 * paths (see `pathToString` in `drafts/validate.ts`):
 *   - `description.intro` — nested object property
 *   - `entities[].links[].type` — array element via `[]` (any index)
 *   - `entities[0].links[1].type` — array element via specific index
 *     (resolves identically to `[]` since JSON Schema arrays describe
 *     a single element type)
 *
 * Walks `properties`, `items`, and unwraps `oneOf` / `anyOf` arms by
 * trying each in turn (a `nullable` field appears as `oneOf: [T, null]`
 * in zod-to-json-schema output; we want the non-null arm).
 */
export function getSchemaAtPath(
  schema: Record<string, unknown>,
  path: string,
): { found: true; schema: Record<string, unknown> } | { found: false; nearestPrefix: string } {
  const tokens = tokenizePath(path);
  let current: unknown = schema;
  let nearest = "";
  for (const token of tokens) {
    const next = stepInto(current, token);
    if (next == null) {
      return { found: false, nearestPrefix: nearest };
    }
    current = next;
    nearest = nearest === "" ? renderToken(token, true) : `${nearest}${renderToken(token, false)}`;
  }
  if (current == null || typeof current !== "object") {
    return { found: false, nearestPrefix: nearest };
  }
  return { found: true, schema: current as Record<string, unknown> };
}

type PathToken = { kind: "key"; name: string } | { kind: "index" };

function tokenizePath(path: string): PathToken[] {
  const tokens: PathToken[] = [];
  let i = 0;
  let buffer = "";
  const flushKey = (): void => {
    if (buffer.length > 0) {
      tokens.push({ kind: "key", name: buffer });
      buffer = "";
    }
  };
  while (i < path.length) {
    const ch = path[i]!;
    if (ch === ".") {
      flushKey();
      i += 1;
      continue;
    }
    if (ch === "[") {
      flushKey();
      const close = path.indexOf("]", i);
      if (close === -1) {
        throw new Error(`Unclosed bracket in path '${path}'`);
      }
      tokens.push({ kind: "index" });
      i = close + 1;
      continue;
    }
    buffer += ch;
    i += 1;
  }
  flushKey();
  return tokens;
}

function renderToken(token: PathToken, first: boolean): string {
  if (token.kind === "index") return "[]";
  return first ? token.name : `.${token.name}`;
}

function stepInto(current: unknown, token: PathToken): unknown {
  if (current == null || typeof current !== "object") return null;
  // Unwrap oneOf / anyOf — try each arm; first one that has the path wins.
  const obj = current as Record<string, unknown>;
  for (const key of ["oneOf", "anyOf"] as const) {
    const arms = obj[key];
    if (Array.isArray(arms)) {
      for (const arm of arms) {
        const stepped = stepInto(arm, token);
        if (stepped != null) return stepped;
      }
      return null;
    }
  }
  if (token.kind === "key") {
    const properties = obj.properties;
    if (properties != null && typeof properties === "object") {
      const props = properties as Record<string, unknown>;
      if (token.name in props) return props[token.name];
    }
    return null;
  }
  // index → step into items
  const items = obj.items;
  if (items == null) return null;
  if (Array.isArray(items)) return items[0] ?? null;
  return items;
}
