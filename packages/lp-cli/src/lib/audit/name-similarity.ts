/**
 * Name parity for performer ↔ entity coverage.
 *
 * The audit asks: does every named performer have a corresponding
 * `entities[]` row by name? It compares **exact equality after a
 * content-agnostic normalize pass** (case-fold, NFD accent-fold,
 * `&`/`+` → `and`, whitespace collapse). No vocabulary lists, no
 * fuzzy thresholds, no scene-specific prefix stripping. If the agent
 * writes `"DJ Aizy"` in `performers` they write `"DJ Aizy"` in
 * `entities[].name` — that mirroring is the editorial discipline the
 * CLI teaches. See AGENTS.md: entity vocabulary is strictly free-form,
 * audits stay structural, never semantic.
 */

/** Normalise a performer/entity name for equality comparison:
 *   1. lowercase
 *   2. NFD-normalise + strip combining marks (`é → e`, `ñ → n`)
 *   3. replace `&` / `+` with ` and `
 *   4. collapse whitespace
 *
 * Returns `""` for blank input. */
export function normalizePerformerName(raw: string): string {
  if (typeof raw !== "string") return "";
  let name = raw.trim().toLowerCase();
  if (!name) return "";
  name = name.normalize("NFD").replace(/[̀-ͯ]/g, "");
  name = name.replace(/\s*[&+]\s*/g, " and ");
  name = name.replace(/\s+/g, " ").trim();
  return name;
}

/**
 * For every non-empty performer, check whether any entity name matches
 * exactly after normalisation. Returns the performers with no match —
 * the "missing entities" the audit flags. Order matches the input
 * `performers` array.
 */
export function findMissingEntityCoverage(
  performers: readonly string[],
  entityNames: readonly string[],
): string[] {
  const trimmedPerformers = performers
    .map((p) => p.trim())
    .filter((p) => p.length > 0);
  if (trimmedPerformers.length === 0) return [];
  const normalizedEntities = new Set(
    entityNames.map(normalizePerformerName).filter((n) => n.length > 0),
  );
  const missing: string[] = [];
  for (const performer of trimmedPerformers) {
    const normalizedPerformer = normalizePerformerName(performer);
    if (!normalizedPerformer) continue;
    if (!normalizedEntities.has(normalizedPerformer)) missing.push(performer);
  }
  return missing;
}
