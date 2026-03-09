const ENTITY_MARKER_PATTERN = /^\s*##\s+Entity:\s*.+$/im;
const EVENT_DETAILS_HEADING = /^#{1,2}\s+Event Details\s*$/im;
const TITLE_HEADING = /^#\s+.+$/m;

export function extractPulseScriptSummary(pulseScript: string): string {
  if (!pulseScript) return '';

  let content = pulseScript;

  const markerMatch = ENTITY_MARKER_PATTERN.exec(content);
  if (markerMatch?.index !== undefined) {
    content = content.slice(0, markerMatch.index).trim();
  }

  const headingMatch = EVENT_DETAILS_HEADING.exec(content);
  if (headingMatch?.index !== undefined) {
    content = content.slice(0, headingMatch.index).trim();
  }

  content = content.replace(TITLE_HEADING, '').trim();

  return content;
}

export function buildFeaturedSummary(
  pulseScript: string | null | undefined,
  fallbackDescription: string | null | undefined,
  overallTheme?: string | null,
  atmosphere?: string | null,
): string {
  const summary = extractPulseScriptSummary(pulseScript ?? '');
  if (summary) {
    return summary;
  }
  const trimmedDescription = fallbackDescription?.trim();
  if (trimmedDescription) return trimmedDescription;
  const trimmedOverallTheme = overallTheme?.trim();
  if (trimmedOverallTheme) return trimmedOverallTheme;
  const trimmedAtmosphere = atmosphere?.trim();
  if (trimmedAtmosphere) return trimmedAtmosphere;
  return '';
}
