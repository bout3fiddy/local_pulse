/**
 * Best-effort `entity_type` → schema.org `@type` mapping for JSON-LD
 * performer nodes.
 *
 * `entity_type` is **free-form** by AGENTS.md rule — there is no enum,
 * no allowlist, no validator. This helper is a lossy *render* convenience
 * for SEO / structured-data purposes only. The default (`PERSON`) is
 * always safe, since a misclassified individual still parses as a valid
 * schema.org entity.
 */

export const SCHEMA_ORG_PERSON = "Person";
export const SCHEMA_ORG_MUSIC_GROUP = "MusicGroup";

const GROUP_KEYWORDS =
  /\b(band|orchestra|ensemble|group|collective|trio|quartet|quintet|sextet|choir|crew|duo|company)\b/i;

export function entityTypeToSchemaOrgType(entityType: string | null | undefined): string {
  const value = (entityType ?? "").trim();
  if (!value) return SCHEMA_ORG_PERSON;
  if (GROUP_KEYWORDS.test(value)) return SCHEMA_ORG_MUSIC_GROUP;
  return SCHEMA_ORG_PERSON;
}
