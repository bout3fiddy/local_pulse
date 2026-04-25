/**
 * Language detection for the `auditLanguage` rule (WP-04).
 *
 * Uses `franc-min`'s 88-language trigram statistics to decide whether a body
 * field reads as English. The charter carves out proper names, song/album
 * titles, opus numbers, book titles, and short quoted phrases — the
 * preprocessor strips `*…*`, `_…_`, and `"…"` quoted titles before scoring
 * so legitimate English copy that quotes a foreign album title is not
 * classified as the foreign language.
 *
 * Rule (locked in by the probe in `.local/lang-detection-probe/`):
 *   - Strip quoted titles, collapse whitespace.
 *   - Skip if the cleaned text is shorter than `MIN_LEN`; franc is unreliable
 *     on short fragments and most short bodies are stage-credit lines or
 *     timestamps that a language audit cannot meaningfully flag.
 *   - Otherwise, English iff franc's top guess is `eng`. Anything else (a
 *     real non-English language, or `und` after stripping) → not English.
 */

import { franc } from "franc-min";

const MIN_LEN = 24;
const QUOTED_TITLE_REGEX = /\*[^*\n]+\*|_[^_\n]+_|"[^"\n]+"/g;
const WHITESPACE_REGEX = /\s+/g;

function stripQuotedTitles(text: string): string {
  return text.replace(QUOTED_TITLE_REGEX, " ").replace(WHITESPACE_REGEX, " ").trim();
}

export type LanguageDecision = "en" | "not-en" | "skip";

export function detectNonEnglish(text: string): LanguageDecision {
  const cleaned = stripQuotedTitles(text);
  if (cleaned.length < MIN_LEN) return "skip";
  const top = franc(cleaned) || "und";
  if (top === "und") return "skip";
  return top === "eng" ? "en" : "not-en";
}
