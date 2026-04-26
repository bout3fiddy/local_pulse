/**
 * Structured representation of the editorial audit the CLI runs before
 * every audit-running surface (`events publish`, `drafts create`,
 * `drafts edit --set`, `drafts lint`); the gate is uniform — any
 * finding blocks.
 *
 * `AUDIT_CHECKS` in `./audit.ts` holds the human-readable prose (served at
 * `/.well-known/localpulse/audit-checks.json`). This module holds the
 * machine-readable counterpart: the list of fields the audit gates, grouped
 * by section, with the `one_of` groups marked so an annotator can stamp
 * individual properties on the published JSON Schema. A consistency test in
 * `libs/api-contracts/tests/audit-required-fields.test.ts` ensures the two
 * lists stay aligned.
 */

import { AUDIT_CHECKS } from "./audit";

export interface AuditRequiredField {
  readonly field: string;
  readonly section: string;
  /** Sibling fields in the same OR-group (the audit passes if any one is set). */
  readonly one_of?: readonly string[];
}

import { EVENT_FIELD_REGISTRY, auditRequiredKeys } from "../events/field-registry";

export const AUDIT_REQUIRED_FIELDS: readonly AuditRequiredField[] =
  auditRequiredKeys(EVENT_FIELD_REGISTRY);

export interface AuditAnnotationSummary {
  readonly description: string;
  /** Always-required fields (flat). */
  readonly required: readonly string[];
  /** OR groups — audit passes when at least one sibling in each group is set. */
  readonly one_of: readonly (readonly string[])[];
  /** Absolute URL to `audit-checks.json`. */
  readonly audit_url: string;
  /** Absolute URL to `charter.md`. */
  readonly charter_url: string;
}

const AUDIT_DESCRIPTION =
  "Editorial audit blocks publish unless these fields are present. See audit_url for the full rule list and charter_url for the prose rationale.";

export function buildAuditAnnotationSummary(urls: {
  auditUrl: string;
  charterUrl: string;
  /** Field names to omit from the summary (e.g. wire-only fields when
   * annotating a CLI-input JSON Schema). Filtered out of `required`
   * and from any `one_of` group. */
  omitFields?: ReadonlySet<string>;
}): AuditAnnotationSummary {
  const omit = urls.omitFields ?? new Set<string>();
  const required: string[] = [];
  const groups = new Map<string, string[]>();
  for (const entry of AUDIT_REQUIRED_FIELDS) {
    if (omit.has(entry.field)) continue;
    if (!entry.one_of) {
      required.push(entry.field);
      continue;
    }
    const key = entry.one_of.join("|");
    if (!groups.has(key)) {
      groups.set(
        key,
        entry.one_of.filter((f) => !omit.has(f)),
      );
    }
  }
  return {
    description: AUDIT_DESCRIPTION,
    required,
    one_of: Array.from(groups.values()).filter((group) => group.length > 0),
    audit_url: urls.auditUrl,
    charter_url: urls.charterUrl,
  };
}

/**
 * Stamp each property mentioned in `AUDIT_REQUIRED_FIELDS` with
 * `x-localpulse-audit-required`:
 *   - `true` for always-required fields
 *   - the OR-group identifier (joined by "|") for one-of fields
 *
 * Returns a new object; does not mutate the input. Properties not present
 * in the input are skipped silently — the schema is the authority on which
 * keys exist.
 */
export function annotatePropertiesWithAudit(
  properties: Record<string, unknown>,
): Record<string, unknown> {
  const annotated: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(properties)) {
    annotated[key] = value;
  }
  for (const entry of AUDIT_REQUIRED_FIELDS) {
    const existing = annotated[entry.field];
    if (existing === undefined || typeof existing !== "object" || existing === null) continue;
    const marker: true | string = entry.one_of ? entry.one_of.join("|") : true;
    annotated[entry.field] = {
      ...(existing as Record<string, unknown>),
      "x-localpulse-audit-required": marker,
    };
  }
  return annotated;
}

/** Section names covered by `AUDIT_REQUIRED_FIELDS`. Exposed for tests. */
export function auditRequiredSections(): readonly string[] {
  return Array.from(new Set(AUDIT_REQUIRED_FIELDS.map((f) => f.section)));
}

/** `AUDIT_CHECKS` sections — exposed here so consumers can cross-check. */
export function auditCheckSections(): readonly string[] {
  return AUDIT_CHECKS.map((c) => c.section);
}
