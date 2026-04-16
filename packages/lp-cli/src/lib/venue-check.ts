/**
 * Silent on network failure or missing auth — an infra outage must not
 * block draft creation or publish. `drafts lint` never calls this path.
 */
import { buildApiUrl } from "./api-url";
import { finding, type AuditFinding } from "./event-draft-audit";

const TIMEOUT_MS = 5000;
const GUIDE_REF = "`localpulse drafts guide --section venue`";

type PlacesSuggestion = { name?: string | null };

export async function checkVenueWithPlaces(
  venueName: string,
  venueCity: string | null | undefined,
  apiUrl: string,
  token: string,
): Promise<AuditFinding[]> {
  const trimmedName = venueName?.trim() ?? "";
  if (!trimmedName) return [];
  const query = [trimmedName, venueCity?.trim()].filter(Boolean).join(" ");

  const suggestions = await fetchSuggestions(apiUrl, token, query);
  if (suggestions === null) return [];

  if (suggestions.length === 0) {
    return [
      finding(
        "venue_name",
        `Google Places found no venue matching "${venueName}"${venueCity ? ` in "${venueCity}"` : ""}.`,
        `Check spelling, or if this is a room / sub-venue, move it to \`lineup_text\` and use the parent venue as \`venue_name\`. See ${GUIDE_REF}.`,
      ),
    ];
  }

  const topName = suggestions[0]?.name?.trim() ?? "";
  if (!topName || venueMatchesPlace(trimmedName, topName)) return [];

  return [
    finding(
      "venue_name",
      `Google Places resolved "${venueName}${venueCity ? `, ${venueCity}` : ""}" to "${topName}" — different from your \`venue_name\`.`,
      `If "${venueName}" is a room inside "${topName}", use "${topName}" as \`venue_name\` and move "${venueName}" to \`lineup_text\`. See ${GUIDE_REF}.`,
    ),
  ];
}

async function fetchSuggestions(
  apiUrl: string,
  token: string,
  query: string,
): Promise<PlacesSuggestion[] | null> {
  try {
    const url = buildApiUrl(apiUrl, `/api/venues/autocomplete?query=${encodeURIComponent(query)}`);
    const response = await fetch(url, {
      method: "GET",
      headers: { accept: "application/json", Authorization: `Bearer ${token}` },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    if (!response.ok) return null;
    const payload = (await response.json()) as { suggestions?: PlacesSuggestion[] };
    return payload.suggestions ?? [];
  } catch {
    return null;
  }
}

const MIN_MATCH_LENGTH = 3;

function venueMatchesPlace(venueName: string, placeName: string): boolean {
  const v = normalize(venueName);
  const p = normalize(placeName);
  if (!v || !p) return false;
  if (v === p) return true;
  const shorter = v.length <= p.length ? v : p;
  if (shorter.length < MIN_MATCH_LENGTH) return false;
  return v.includes(p) || p.includes(v);
}

function normalize(s: string): string {
  return s.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
}
