/**
 * CLI-side action annotator for schema-validation findings.
 *
 * `ValidationFinding` from `@localpulse/api-contracts` is deliberately
 * minimal (`{field, message}`) so the cross-runtime contract stays
 * value-free. The CLI layers on top of it by:
 *
 *   - `action`: a prose pointer naming the relevant charter section
 *     (rendered on the `/dev` devdocs page).
 *   - `next_action`: a structured `{action: "fix_input", target_field,
 *     charter_section?}` so `--json` consumers can drive per-field
 *     repair without parsing the prose.
 *
 * Section IDs come from `CHARTER_SECTIONS` so a charter rename triggers
 * a compile error here instead of silently rotting the action lines.
 */

import { CHARTER_SECTIONS } from "@localpulse/api-contracts/docs";
import type { ValidationFinding } from "@localpulse/api-contracts";

type CharterSectionId = (typeof CHARTER_SECTIONS)[number]["id"];

export type AnnotatedFinding = ValidationFinding & {
  action?: string;
  next_action: {
    action: "fix_input";
    target_field: string;
    charter_section?: CharterSectionId;
  };
};

const FIELD_TO_SECTION: ReadonlyArray<[RegExp, CharterSectionId]> = [
  [/^description_paragraphs/, "paragraphs"],
  [/^description\b/, "description"],
  [/^entities/, "entities"],
  [/^performers/, "performers"],
  [/^embed_urls/, "embeds"],
  [/^pricing/, "pricing"],
  [/^lineup_text/, "lineup"],
  [/^tags/, "tags"],
  [/^venue_name|^venue_city|^venue_address/, "venue"],
];

function resolveSection(field: string): CharterSectionId | null {
  for (const [pattern, section] of FIELD_TO_SECTION) {
    if (pattern.test(field)) return section;
  }
  return null;
}

export function annotateFinding(finding: ValidationFinding): AnnotatedFinding {
  const section = resolveSection(finding.field);
  const next_action: AnnotatedFinding["next_action"] = {
    action: "fix_input",
    target_field: finding.field,
    ...(section ? { charter_section: section } : {}),
  };
  if (!section) return { ...finding, next_action };
  return {
    ...finding,
    action: `See the \`${section}\` section of the editorial charter on the \`/dev\` devdocs page.`,
    next_action,
  };
}

export function annotateFindings(
  findings: readonly ValidationFinding[],
): AnnotatedFinding[] {
  return findings.map(annotateFinding);
}
