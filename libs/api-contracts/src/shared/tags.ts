/**
 * Free-entry tag normalizer.
 *
 * Pipeline:
 *   1. stringify + trim + lowercase
 *   2. collapse whitespace runs → single hyphen
 *   3. strip any character that is not lowercase alnum, `-`, or `&`
 *      (NFKD-folds accents before the strip so Unicode inputs are
 *      treated consistently)
 *   4. trim leading/trailing dashes
 *   5. cap at `MAX_TAG_LENGTH`
 *
 * Deduplication (normalize_tags) preserves first-occurrence order and
 * caps at `MAX_TAGS`.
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

  // NFKD fold strips combining marks so accented letters (e.g. "café") become
  // plain ASCII before the char-class strip.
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
