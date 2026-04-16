/**
 * Split prose on blank lines into clean, trimmed paragraphs. Used by the
 * event and draft-event content-editable editors that round-trip prose
 * through `description_paragraphs: string[]`.
 */
export function parseParagraphs(text: string): string[] {
  return text
    .trim()
    .split(/\n\s*\n/)
    .map((p) => p.trim())
    .filter(Boolean);
}

export function getInitials(
  name: string | null | undefined,
  maxLetters = 2,
  fallback = '?'
): string {
  const trimmed = name?.trim();
  if (!trimmed) return fallback;
  const parts = trimmed.split(/\s+/).filter(Boolean);
  if (parts.length === 0) return fallback;
  return parts.slice(0, maxLetters).map((part) => part[0]).join('').toUpperCase();
}
