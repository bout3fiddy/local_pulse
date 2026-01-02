const ENTITY_SEPARATOR = '=== ENTITY:';
const EVENT_DETAILS_HEADING = /^#{1,2}\s+Event Details\s*$/im;
const TITLE_HEADING = /^#\s+.+$/m;

export function extractPulseScriptSummary(pulseScript: string): string {
  if (!pulseScript) return '';

  let content = pulseScript;

  if (content.includes(ENTITY_SEPARATOR)) {
    content = content.split(ENTITY_SEPARATOR)[0].trim();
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
  fallbackDescription: string | null | undefined
): string {
  const summary = extractPulseScriptSummary(pulseScript ?? '');
  if (summary) {
    return summary;
  }
  return fallbackDescription?.trim() ?? '';
}
