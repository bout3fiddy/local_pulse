export function escapeHtml(text: string): string {
  if (!text) return '';
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

export function highlightNumbers(text: string): string {
  if (!text) return '';
  let result = escapeHtml(text);
  const numberPattern = /([€$£]?\d+(?:[.:,]\d+)?(?:\s*-\s*[€$£]?\d+(?:[.:,]\d+)?)?)/g;
  return result.replace(numberPattern, '<span class="expanded-number-highlight">$1</span>');
}

const CTA_KEYWORDS = ['ticket', 'buy', 'rsvp', 'register', 'book', 'get tickets', 'koop'];

export function isCTA(text: string): boolean {
  const lower = text.toLowerCase();
  return CTA_KEYWORDS.some(keyword => lower.includes(keyword));
}

const TAG_KEYS = ['genre', 'vibe', 'style', 'type', 'category', 'tags', 'mood'];

export function isTagKey(key: string): boolean {
  return TAG_KEYS.includes(key.toLowerCase().trim());
}

export const KEY_VALUE_PATTERN = /^\*\*([^*:]+):\*\*\s*(.+)$/;
