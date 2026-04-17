/**
 * Free-entry tag normalizer — port of
 * `src/local_pulse/shared/tag_normalizer.py`.
 *
 * Pipeline (matches Python exactly):
 *   1. stringify + trim + lowercase
 *   2. collapse whitespace runs → single hyphen
 *   3. strip any character that is not lowercase alnum, `-`, or `&`
 *      (NOTE: the Python regex is `[^a-z0-9&\-]`; NFKD-folding accents
 *      before regex strip keeps Unicode inputs aligned with the Python
 *      behaviour, which also loses accents once `_TAG_CHAR_RE` runs.)
 *   4. trim leading/trailing dashes
 *   5. cap at `MAX_TAG_LENGTH`
 *
 * Deduplication (normalize_tags) preserves first-occurrence order and
 * caps at `MAX_TAGS`, matching the backend.
 */
import { z } from "zod";

/**
 * Cap on the normalized output length. Distinct from `MAX_TAGS` in
 * `event-draft-data.ts` (which caps the raw input array before
 * normalization).
 */
export const MAX_NORMALIZED_TAGS = 20;
export const MAX_TAG_LENGTH = 64;

const WHITESPACE_RE = /\s+/g;
const TAG_CHAR_RE = /[^a-z0-9&-]/g;

export function normalizeTag(raw: unknown): string | null {
  if (raw === null || raw === undefined) return null;
  const str = typeof raw === "string" ? raw : String(raw);
  const trimmed = str.trim().toLowerCase();
  if (!trimmed) return null;

  // NFKD fold strips combining marks; Python's regex character class
  // drops accented letters as "not in [a-z0-9&-]" too, so folding first
  // keeps the two implementations in step for e.g. "café" -> "cafe".
  const folded = trimmed.normalize("NFKD").replace(/[\u0300-\u036f]/g, "");

  const hyphenated = folded.replace(WHITESPACE_RE, "-");
  const cleaned = hyphenated.replace(TAG_CHAR_RE, "").replace(/^-+|-+$/g, "");
  if (!cleaned) return null;
  return cleaned.slice(0, MAX_TAG_LENGTH);
}

export function normalizeTags(tags: unknown[] | null | undefined): string[] {
  if (!tags || tags.length === 0) return [];
  const seen = new Set<string>();
  const result: string[] = [];
  for (const raw of tags) {
    const normalized = normalizeTag(raw);
    if (!normalized || seen.has(normalized)) continue;
    seen.add(normalized);
    result.push(normalized);
    if (result.length >= MAX_NORMALIZED_TAGS) break;
  }
  return result;
}

