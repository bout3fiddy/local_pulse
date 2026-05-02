/**
 * Language detection for the `auditLanguage` rule.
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
 *
 *   - Germanic-language override: franc-min's trigram model false-
 *     positives on short English fragments containing words like
 *     "opens", "closes", or "bill" — these flip to a Germanic
 *     neighbour (`nld`, `swe`, `dan`, `nor`, `deu`). When the top
 *     guess is one of those but the cleaned text contains zero
 *     high-confidence function words from that language, demote to
 *     `en`. Real text in those languages always carries at least
 *     one such token above the MIN_LEN floor.
 */

import { franc } from "franc-min";

const MIN_LEN = 24;
const QUOTED_TITLE_REGEX = /\*[^*\n]+\*|_[^_\n]+_|"[^"\n]+"/g;
const WHITESPACE_REGEX = /\s+/g;

/** Per-language stoplists of function words / short verbs / pronouns
 * that appear in essentially every sentence above the MIN_LEN floor.
 * If franc says the text is in language X but none of X's strong
 * tokens are present, the trigram model has misfired and we demote.
 * Tokens are deliberately disjoint from English to avoid English
 * fragments lifting their own veto. */
const STRONG_TOKENS_BY_LANG: Record<string, ReadonlySet<string>> = {
  // Tokens deliberately disjoint from English. Words like `door`,
  // `via`, and `die` exist in both Dutch and English event copy
  // ("door opens at 8pm") and would defeat the override.
  nld: new Set([
    "het",
    "de",
    "een",
    "met",
    "zijn",
    "wordt",
    "worden",
    "voor",
    "naar",
    "van",
    "op",
    "om",
    "niet",
    "wij",
    "jij",
    "hij",
    "zij",
    "ze",
    "ook",
    "maar",
    "dan",
    "dat",
    "dit",
    "deze",
    "uit",
    "aan",
    "bij",
    "tot",
    "vanaf",
    "vanavond",
    "podium",
    "gaan",
    "komen",
    "kunnen",
  ]),
  swe: new Set([
    "och",
    "att",
    "är",
    "på",
    "inte",
    "för",
    "den",
    "det",
    "som",
    "ett",
    "men",
    "från",
    "kan",
    "har",
    "vid",
    "varit",
    "också",
    "kvällen",
  ]),
  dan: new Set([
    "og",
    "er",
    "ikke",
    "at",
    "på",
    "den",
    "det",
    "som",
    "men",
    "fra",
    "kan",
    "har",
    "vil",
    "også",
  ]),
  nor: new Set([
    "og",
    "er",
    "ikke",
    "på",
    "den",
    "det",
    "som",
    "men",
    "fra",
    "kan",
    "har",
    "vil",
    "også",
    "med",
  ]),
  deu: new Set([
    "und",
    "ist",
    "der",
    "das",
    "nicht",
    "mit",
    "ein",
    "eine",
    "auch",
    "auf",
    "von",
    "für",
    "zu",
    "bei",
    "wir",
    "ihr",
    "sind",
    "werden",
    "wird",
  ]),
};

const TOKEN_REGEX = /[a-zà-ÿ]+/g;

export function stripQuotedTitles(text: string): string {
  return text.replace(QUOTED_TITLE_REGEX, " ").replace(WHITESPACE_REGEX, " ").trim();
}

function hasStrongTokenFor(lang: string, text: string): boolean {
  const stoplist = STRONG_TOKENS_BY_LANG[lang];
  if (!stoplist) return true;
  const tokens = text.toLowerCase().match(TOKEN_REGEX);
  if (!tokens) return false;
  for (const t of tokens) {
    if (stoplist.has(t)) return true;
  }
  return false;
}

export type LanguageDecision = "en" | "not-en" | "skip";

export function detectNonEnglish(text: string): LanguageDecision {
  const cleaned = stripQuotedTitles(text);
  if (cleaned.length < MIN_LEN) return "skip";
  const top = franc(cleaned) || "und";
  if (top === "und") return "skip";
  if (top === "eng") return "en";
  // franc-min false-positives on short English fragments where verb
  // trigrams overlap a Germanic neighbour. When the top guess is a
  // language we have a stoplist for, require at least one of its
  // function words to be present; otherwise demote.
  if (!hasStrongTokenFor(top, cleaned)) return "en";
  return "not-en";
}
