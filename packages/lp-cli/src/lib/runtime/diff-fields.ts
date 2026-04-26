/**
 * Compute the ordered diff produced by a batch of `--set key=value`
 * overrides, for `--dry-run` envelopes on `events edit` and
 * `drafts edit`. Each entry is `{ field, before, after }` where `before`
 * is whatever the source object holds today (or `null` if the key isn't
 * present) and `after` is the override.
 *
 * Order follows insertion order of `overrides` so the agent reads the
 * diff in the same order they wrote the `--set` flags. Equal values
 * (deep-equal via JSON serialization) are still surfaced as a no-op
 * change so a dry-run that says "nothing changed" is observable, not
 * silent.
 */

export type FieldChange = {
  field: string;
  before: unknown;
  after: unknown;
  changed: boolean;
};

export function computeFieldChanges(
  current: Record<string, unknown>,
  overrides: Record<string, unknown>,
): FieldChange[] {
  const changes: FieldChange[] = [];
  for (const [field, after] of Object.entries(overrides)) {
    const before = field in current ? current[field] : null;
    changes.push({ field, before, after, changed: !deepEqual(before, after) });
  }
  return changes;
}

function deepEqual(a: unknown, b: unknown): boolean {
  if (a === b) return true;
  if (a === null || b === null) return false;
  if (typeof a !== "object" || typeof b !== "object") return false;
  // Cheap, deterministic structural compare. Values come from
  // `parseFieldValue` (primitives + JSON-decoded objects/arrays) so
  // round-tripping through JSON is safe — no Dates, no Maps, no NaN.
  return JSON.stringify(a) === JSON.stringify(b);
}

/**
 * Render a `FieldChange.before` / `FieldChange.after` value as a single
 * human-readable line for `--dry-run` text output. Truncates long
 * values so the diff stays scannable; the `--json` envelope carries the
 * untruncated payload.
 */
export function formatDryRunValue(value: unknown): string {
  if (value === null) return "null";
  if (value === undefined) return "(unset)";
  const display = typeof value === "object" ? JSON.stringify(value) : String(value);
  return display.length > 80 ? `${display.slice(0, 77)}...` : display;
}
