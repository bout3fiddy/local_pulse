/**
 * Fuzzy name parity for performer ↔ entity coverage.
 *
 * Coverage by exact match is too strict — agents reasonably write
 * `"DJ Aizy"` in `performers[]` and `"Aizy"` in `entities[].name`.
 * Coverage by count is too loose — one entity with any name passes.
 * Dice's coefficient on character bigrams strikes the right balance:
 * normalised stage-name prefixes (`DJ `, `MC `, `feat. `, …) and
 * accent-folded characters share enough bigrams that real performers
 * match, while unrelated names land near zero.
 */

/** Threshold for the Dice's coefficient match. Tunable in source.
 * Empirically: identical strings = 1.0, single-char typo on a 4-char
 * name = ~0.67, totally unrelated names = ≤ 0.2. */
export const NAME_PARITY_DICE_THRESHOLD = 0.6;

/** Stage-name prefixes stripped before comparison. Lowercase, with
 * the trailing space; the normalizer matches case-insensitively. */
export const STAGE_NAME_PREFIXES = [
  "dj ",
  "mc ",
  "feat. ",
  "ft. ",
  "feat ",
  "ft ",
  "live: ",
] as const;

/** Normalise a performer/entity name for fuzzy comparison:
 *   1. lowercase
 *   2. NFD-normalise + strip combining marks (`é → e`, `ñ → n`)
 *   3. replace `&` / `+` with ` and `
 *   4. strip a leading stage-name prefix (`DJ Aizy` → `Aizy`)
 *   5. collapse whitespace
 *
 * Returns `""` for blank input. */
export function normalizePerformerName(raw: string): string {
  if (typeof raw !== "string") return "";
  let name = raw.trim().toLowerCase();
  if (!name) return "";
  name = name.normalize("NFD").replace(/[̀-ͯ]/g, "");
  name = name.replace(/\s*[&+]\s*/g, " and ");
  for (const prefix of STAGE_NAME_PREFIXES) {
    if (name.startsWith(prefix)) {
      name = name.slice(prefix.length);
      break;
    }
  }
  name = name.replace(/\s+/g, " ").trim();
  return name;
}

/** Dice's coefficient over character bigrams. Returns `1.0` for
 * identical non-empty strings, `0.0` for disjoint, fractional in
 * between. Empty inputs return `0.0`. Single-character inputs fall
 * back to exact equality — the bigram set is empty for length-1
 * strings, so without the carve-out a real one-letter performer
 * (`"Q"`, the Dutch hip-hop artist) would never match any entity. */
export function diceCoefficient(a: string, b: string): number {
  if (!a || !b) return 0;
  if (a === b) return 1;
  if (a.length < 2 || b.length < 2) return 0;
  const aBigrams = bigrams(a);
  const bBigrams = bigrams(b);
  let intersection = 0;
  for (const [bg, count] of aBigrams) {
    const other = bBigrams.get(bg);
    if (other) intersection += Math.min(count, other);
  }
  const total =
    sumBigrams(aBigrams) + sumBigrams(bBigrams);
  return (2 * intersection) / total;
}

function bigrams(s: string): Map<string, number> {
  const out = new Map<string, number>();
  for (let i = 0; i < s.length - 1; i += 1) {
    const bg = s.slice(i, i + 2);
    out.set(bg, (out.get(bg) ?? 0) + 1);
  }
  return out;
}

function sumBigrams(map: Map<string, number>): number {
  let total = 0;
  for (const count of map.values()) total += count;
  return total;
}

/**
 * For every non-empty performer, find the entity whose normalized
 * name has the highest Dice's coefficient. Returns the performers
 * whose best match falls below `NAME_PARITY_DICE_THRESHOLD` — the
 * "missing entities" that the audit flags. Order matches the input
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
  const normalizedEntities = entityNames
    .map(normalizePerformerName)
    .filter((n) => n.length > 0);
  const missing: string[] = [];
  for (const performer of trimmedPerformers) {
    const normalizedPerformer = normalizePerformerName(performer);
    if (!normalizedPerformer) continue;
    let bestScore = 0;
    for (const entity of normalizedEntities) {
      const score = diceCoefficient(normalizedPerformer, entity);
      if (score > bestScore) bestScore = score;
      if (bestScore === 1) break;
    }
    if (bestScore < NAME_PARITY_DICE_THRESHOLD) missing.push(performer);
  }
  return missing;
}
