/**
 * Infra outage must not block draft creation or publish, but silently
 * pretending the check passed loses signal. `checkVenueWithPlaces`
 * returns `{findings, warnings}` — findings block/warn per the caller's
 * audit policy, warnings surface in `check_warnings[]` on the JSON
 * output so agents see that the probe didn't complete.
 *
 * `drafts lint` never calls this path (no network); only publish and
 * drafts create invoke it.
 */
import { buildApiUrl } from "../wire/api-url";
import {
  finding,
  type AuditFinding,
  type LivenessAuditResult,
} from "./event-draft-audit";

const TIMEOUT_MS = 5000;
const GUIDE_REF = "`localpulse drafts guide --section venue`";

type PlacesSuggestion = { name?: string | null };

export type VenueCheckResult = Pick<LivenessAuditResult, "findings" | "warnings">;

export async function checkVenueWithPlaces(
  venueName: string,
  venueCity: string | null | undefined,
  apiUrl: string,
  token: string,
): Promise<VenueCheckResult> {
  const trimmedName = venueName?.trim() ?? "";
  if (!trimmedName) return { findings: [], warnings: [] };
  const query = [trimmedName, venueCity?.trim()].filter(Boolean).join(" ");

  const outcome = await fetchSuggestions(apiUrl, token, query);
  if (outcome.kind === "unreachable") {
    return {
      findings: [],
      warnings: [
        finding(
          "venue_name",
          `Venue check couldn't reach Google Places for "${venueName}".`,
          `Network error (${outcome.detail}). The draft was not evaluated against Places; re-run with a stable connection to verify venue shape. See ${GUIDE_REF}.`,
        ),
      ],
    };
  }

  const suggestions = outcome.suggestions;
  if (suggestions.length === 0) {
    return {
      findings: [
        finding(
          "venue_name",
          `Google Places found no venue matching "${venueName}"${venueCity ? ` in "${venueCity}"` : ""}.`,
          `Check spelling, or if this is a room / sub-venue, move it to \`lineup_text\` and use the parent venue as \`venue_name\`. See ${GUIDE_REF}.`,
        ),
      ],
      warnings: [],
    };
  }

  const topName = suggestions[0]?.name?.trim() ?? "";
  if (!topName || venueMatchesPlace(trimmedName, topName)) {
    return { findings: [], warnings: [] };
  }

  return {
    findings: [
      finding(
        "venue_name",
        `Google Places resolved "${venueName}${venueCity ? `, ${venueCity}` : ""}" to "${topName}" — different from your \`venue_name\`.`,
        `If "${venueName}" is a room inside "${topName}", use "${topName}" as \`venue_name\` and move "${venueName}" to \`lineup_text\`. See ${GUIDE_REF}.`,
      ),
    ],
    warnings: [],
  };
}

type FetchOutcome =
  | { kind: "ok"; suggestions: PlacesSuggestion[] }
  | { kind: "unreachable"; detail: string };

async function fetchSuggestions(
  apiUrl: string,
  token: string,
  query: string,
): Promise<FetchOutcome> {
  try {
    const url = buildApiUrl(apiUrl, `/api/venues/autocomplete?query=${encodeURIComponent(query)}`);
    const response = await fetch(url, {
      method: "GET",
      headers: { accept: "application/json", Authorization: `Bearer ${token}` },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    if (!response.ok) {
      return { kind: "unreachable", detail: `HTTP ${response.status}` };
    }
    const payload = (await response.json()) as { suggestions?: PlacesSuggestion[] };
    return { kind: "ok", suggestions: payload.suggestions ?? [] };
  } catch (err) {
    const detail = err instanceof Error ? err.message : String(err);
    return { kind: "unreachable", detail };
  }
}

function venueMatchesPlace(venueName: string, placeName: string): boolean {
  const v = normalize(venueName);
  const p = normalize(placeName);
  if (!v || !p) return false;
  if (v === p) return true;
  // Word-level containment: the shorter name's tokens must all appear as
  // standalone words in the longer name. That catches "paradiso" inside
  // "paradiso amsterdam" but does not flag short venue names like "Bar"
  // or "Art" as matching every Places result that happens to contain
  // those letters as a substring.
  const vWords = new Set(v.split(/\s+/).filter(Boolean));
  const pWords = new Set(p.split(/\s+/).filter(Boolean));
  const [shorter, longer] =
    vWords.size <= pWords.size ? [vWords, pWords] : [pWords, vWords];
  if (shorter.size === 0) return false;
  for (const token of shorter) if (!longer.has(token)) return false;
  return true;
}

function normalize(s: string): string {
  // Unicode-aware folding: NFKD split + strip combining marks, so "Café"
  // folds to "cafe" and matches Places' "Cafe". Keeping all Unicode
  // letters (not just [a-z]) means we don't drop non-Latin scripts,
  // while non-letter/digit characters still collapse to spaces.
  return s
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim();
}
