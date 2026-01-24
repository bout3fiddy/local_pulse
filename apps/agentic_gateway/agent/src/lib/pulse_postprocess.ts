const SPOTIFY_CANONICAL_PATTERN = /https?:\/\/(?:open\.)?spotify\.com\/(?:embed\/)?(artist|track|album|playlist)\/([a-zA-Z0-9]+)/i;
const HEADLINER_SECTION_PATTERN = /\n\n=== HEADLINER ===(.*?)(?=\n\n===|\Z)/s;
const SPOTIFY_URL_PATTERN = /Spotify URL:\s*(\S+)/i;
const ENTITY_SEPARATOR = '## Entity:';

export function cleanPulseScript(output: string): string {
  let cleaned = (output ?? '').trim();
  if (cleaned.startsWith('```') && cleaned.endsWith('```')) {
    const firstNewline = cleaned.indexOf('\n');
    cleaned = firstNewline > 0 ? cleaned.slice(firstNewline + 1, -3) : '';
  }
  return cleaned.trim();
}

export function collectSpotifyVariants(url: string): Set<string> {
  const variants = new Set<string>();
  if (!url) return variants;
  variants.add(url);
  const match = SPOTIFY_CANONICAL_PATTERN.exec(url);
  if (!match) return variants;
  const kind = match[1];
  const id = match[2];
  variants.add(`https://open.spotify.com/${kind}/${id}`);
  variants.add(`https://open.spotify.com/embed/${kind}/${id}`);
  return variants;
}

export function dedupeUrlLines(content: string, targetUrls: Set<string>, keepFirst: boolean): string {
  if (!content || targetUrls.size === 0) return content;
  const hasTarget = [...targetUrls].some((url) => content.includes(url));
  if (!hasTarget) return content;

  const lines = content.split('\n');
  const deduped: string[] = [];
  let seen = false;
  for (const line of lines) {
    const lineHasTarget = [...targetUrls].some((url) => line.includes(url));
    if (lineHasTarget) {
      if (keepFirst && !seen) {
        deduped.push(line);
        seen = true;
      }
      continue;
    }
    deduped.push(line);
  }
  const trailingNewline = content.endsWith('\n') ? '\n' : '';
  return deduped.join('\n') + trailingNewline;
}

export function stripNonHeadlinerSpotify(content: string, headlinerVariants: Set<string>): string {
  if (!content) return content;
  if (!SPOTIFY_CANONICAL_PATTERN.test(content)) return content;

  const cleanedLines: string[] = [];
  for (const line of content.split('\n')) {
    if (SPOTIFY_CANONICAL_PATTERN.test(line)) {
      if ([...headlinerVariants].some((url) => line.includes(url))) {
        cleanedLines.push(line);
      }
      continue;
    }
    cleanedLines.push(line);
  }
  const trailingNewline = content.endsWith('\n') ? '\n' : '';
  return cleanedLines.join('\n') + trailingNewline;
}

export function insertHeadlinerUrl(mainContent: string, headlinerUrl: string): string {
  if (!mainContent || mainContent.includes(headlinerUrl)) return mainContent;
  const lines = mainContent.split('\n');
  let insertIdx = lines.findIndex((line) => line.trim().startsWith('## '));
  if (insertIdx < 0) insertIdx = lines.length;

  if (insertIdx > 0 && lines[insertIdx - 1]?.trim()) {
    lines.splice(insertIdx, 0, '');
    insertIdx += 1;
  }
  lines.splice(insertIdx, 0, headlinerUrl);
  if (insertIdx + 1 < lines.length && lines[insertIdx + 1]?.trim()) {
    lines.splice(insertIdx + 1, 0, '');
  }
  return lines.join('\n');
}

export function extractHeadlinerSpotifyUrl(contextDocument: string): string | null {
  if (!contextDocument) return null;
  const sectionMatch = HEADLINER_SECTION_PATTERN.exec(contextDocument);
  if (!sectionMatch) return null;
  const urlMatch = SPOTIFY_URL_PATTERN.exec(sectionMatch[1] ?? '');
  if (!urlMatch) return null;
  return urlMatch[1].trim();
}

export function dedupeHeadlinerSpotify(pulseScript: string, headlinerUrl: string | null): string {
  if (!pulseScript || !headlinerUrl) return pulseScript;
  const variants = collectSpotifyVariants(headlinerUrl);
  if (variants.size === 0) return pulseScript;

  if (!pulseScript.includes(ENTITY_SEPARATOR)) {
    let mainContent = insertHeadlinerUrl(pulseScript, headlinerUrl);
    mainContent = stripNonHeadlinerSpotify(mainContent, variants);
    return dedupeUrlLines(mainContent, variants, true);
  }

  const [mainContentRaw, entityBlock] = pulseScript.split(ENTITY_SEPARATOR, 2);
  let mainContent = mainContentRaw;
  if (![...variants].some((url) => mainContent.includes(url))) {
    mainContent = insertHeadlinerUrl(mainContent, headlinerUrl);
  }
  mainContent = stripNonHeadlinerSpotify(mainContent, variants);

  const mainDeduped = dedupeUrlLines(mainContent, variants, true);
  const entityDeduped = dedupeUrlLines(`${ENTITY_SEPARATOR}${entityBlock ?? ''}`, variants, false);
  return mainDeduped + entityDeduped;
}
