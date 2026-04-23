/**
 * CLI-side action annotator for schema-validation findings.
 *
 * `ValidationFinding` from `@localpulse/api-contracts` is deliberately
 * minimal (`{field, message}`) so the cross-runtime contract stays
 * value-free. The CLI layers on top of it by pointing each finding at
 * the relevant `drafts guide --section <name>` when the field prefix
 * matches a known charter section.
 *
 * Section IDs come from `CHARTER_SECTIONS` so a charter rename triggers
 * a compile error here instead of silently rotting the action lines.
 * Mapping is conservative: fields without a dedicated section (`title`,
 * `event_datetime_ranges`, …) fall through unannotated.
 */

import { CHARTER_SECTIONS } from "@localpulse/api-contracts/docs";
import type { ValidationFinding } from "@localpulse/api-contracts";

export type AnnotatedFinding = ValidationFinding & { action?: string };

type CharterSectionId = (typeof CHARTER_SECTIONS)[number]["id"];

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
  if (!section) return { ...finding };
  return {
    ...finding,
    action: `See \`localpulse drafts guide --section ${section}\`.`,
  };
}

export function annotateFindings(
  findings: readonly ValidationFinding[],
): AnnotatedFinding[] {
  return findings.map(annotateFinding);
}
