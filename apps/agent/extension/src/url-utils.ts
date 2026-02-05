export function decodeScriptUrl(raw: string): string {
  return raw
    .replace(/\\u0026/g, '&')
    .replace(/\\\//g, '/')
    .replace(/&amp;/g, '&');
}

export function escapeRegex(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

export function extractPosterFilename(url: string | null): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    const file = parsed.pathname.split('/').pop();
    return file || null;
  } catch {
    return null;
  }
}

export function findVideoUrlInHtml(html: string, posterFilename: string | null): string | null {
  if (!html || !posterFilename) return null;
  const escaped = escapeRegex(posterFilename);
  const pattern = new RegExp(`${escaped}.*?video_versions.*?url":(".*?")`, 's');
  const match = html.match(pattern);
  if (!match?.[1]) return null;
  try {
    const decoded = JSON.parse(match[1]);
    return decodeScriptUrl(decoded);
  } catch {
    const cleaned = match[1].replace(/^"|"$/g, '');
    return decodeScriptUrl(cleaned);
  }
}
