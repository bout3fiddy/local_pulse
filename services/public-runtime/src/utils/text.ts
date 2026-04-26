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

/**
 * Round-trips with `parseParagraphs(el.innerText)`: Chrome joins
 * adjacent block children's text with `\n\n`, so real `<p>` elements
 * (not `<div>`, not `textContent`) preserve paragraph boundaries on
 * read-back.
 */
export function renderParagraphsInto(
  el: HTMLElement,
  paragraphs: readonly string[],
): void {
  el.replaceChildren(
    ...paragraphs.map((text) => {
      const p = document.createElement('p');
      p.textContent = text;
      return p;
    }),
  );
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
