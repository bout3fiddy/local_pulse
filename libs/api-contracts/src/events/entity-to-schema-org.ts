/**
 * Schema.org `@type` constant for JSON-LD performer nodes.
 *
 * Entity vocabulary (`entity_type`, `event_role`, performer taxonomies)
 * is strictly free-form by AGENTS.md policy. Pattern-matching on those
 * values is a bug — we do not classify user-chosen taxonomies into
 * `MusicGroup`/`PerformingGroup`/etc. Every performer node emits
 * `Person`, which is always a valid schema.org entity and a safe
 * default regardless of the underlying free-form type.
 */

export const SCHEMA_ORG_PERSON = "Person";
