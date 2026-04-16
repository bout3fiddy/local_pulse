/**
 * Pure helpers for interpreting venue-autocomplete `VenueSuggestion` payloads.
 *
 * `fetchVenueAutocompleteSuggestions` returns a `subtitle` that carries the
 * venue address (e.g. `"Stationsplein 15, 1017 PH Amsterdam, Netherlands"`).
 * Both `EventPage` (live edit mode) and `DraftEventPage` need to pull a clean
 * city name out of that subtitle when the user picks a suggestion — this is
 * the single source of truth for that parsing rule.
 */

/**
 * Extract a display-ready city from a venue-autocomplete subtitle.
 *
 * The subtitle convention is comma-separated address parts, e.g.
 *   `"Stationsplein 15, 1017 PH Amsterdam, Netherlands"`.
 * We take the second-to-last segment (`"1017 PH Amsterdam"`) and strip any
 * leading postal prefix (`"1017 PH "`) so the caller gets `"Amsterdam"`.
 *
 * Returns `null` when the subtitle is empty or the expected comma shape is
 * not present — callers treat `null` as "keep whatever city the draft already
 * has" rather than overwriting with garbage.
 */
export function extractCityFromVenueSuggestion(
  subtitle: string | null | undefined,
): string | null {
  const trimmed = subtitle?.trim() ?? '';
  if (!trimmed) return null;

  const candidate = trimmed.split(',').slice(-2, -1)[0]?.trim() ?? '';
  if (!candidate) return null;

  // Postal prefixes look like `1017 PH ` (NL), `75001 ` (FR), `SW1A 1AA ` (UK).
  // The regex below tolerates 3–5 digits, optional 0–2 uppercase letters, then
  // the required separating whitespace that comes before the city word.
  const stripped = candidate.replace(/^\d{3,5}\s*[A-Z]{0,2}\s+/, '').trim();
  return stripped || null;
}
