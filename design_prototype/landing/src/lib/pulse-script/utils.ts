export function escapeHtml(text: string): string {
  if (!text) return '';
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

const ALLOWED_URL_SCHEMES = ['http:', 'https:', 'mailto:', 'tel:'];
const DANGEROUS_URL_SCHEMES = ['javascript:', 'data:', 'vbscript:', 'file:'];

export function sanitizeUrl(url: string): string {
  if (!url) return '#';

  const trimmed = url.trim();
  if (!trimmed) return '#';

  let decoded: string;
  try {
    decoded = decodeURIComponent(trimmed);
  } catch {
    decoded = trimmed;
  }

  const normalized = decoded.toLowerCase().replace(/\s/g, '');

  for (const scheme of DANGEROUS_URL_SCHEMES) {
    if (normalized.startsWith(scheme)) {
      return '#';
    }
  }

  if (trimmed.includes(':') && !trimmed.startsWith('//')) {
    const schemeMatch = trimmed.match(/^([a-zA-Z][a-zA-Z0-9+.-]*:)/);
    if (schemeMatch) {
      const scheme = schemeMatch[1].toLowerCase();
      if (!ALLOWED_URL_SCHEMES.includes(scheme)) {
        return '#';
      }
    }
  }

  return trimmed;
}

export const EXTERNAL_LINK_REL = 'noopener noreferrer';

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
