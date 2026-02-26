export function escapeHtml(text: string): string {
  if (!text) return '';
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

const ENTITY_FALLBACKS: Record<string, string> = {
  '&gt;': '>',
  '&lt;': '<',
  '&amp;': '&',
  '&#39;': "'",
  '&quot;': '"',
};

export function decodeHtmlEntities(text: string): string {
  if (!text || !text.includes('&')) return text;

  if (typeof DOMParser !== 'undefined') {
    const decoded = new DOMParser().parseFromString(text, 'text/html').documentElement.textContent;
    return decoded ?? text;
  }

  let decoded = text;
  for (const [entity, value] of Object.entries(ENTITY_FALLBACKS)) {
    decoded = decoded.replace(new RegExp(entity, 'gi'), value);
  }
  return decoded;
}

/**
 * Allowed URL schemes for external links.
 * Only these schemes are considered safe for href attributes.
 */
const ALLOWED_URL_SCHEMES = ['http:', 'https:', 'mailto:', 'tel:'];

/**
 * Dangerous URL schemes that must be rejected to prevent XSS.
 * This is an explicit blocklist for defense-in-depth.
 */
const DANGEROUS_URL_SCHEMES = ['javascript:', 'data:', 'vbscript:', 'file:'];

/**
 * Sanitize a URL for safe use in href attributes.
 * Prevents DOM XSS via javascript:, data:, vbscript:, and other dangerous schemes.
 *
 * @param url - The URL to sanitize
 * @returns Sanitized URL or '#' if the URL is invalid/dangerous
 */
export function sanitizeUrl(url: string): string {
  if (!url) return '#';

  // Trim and normalize
  const trimmed = url.trim();
  if (!trimmed) return '#';

  // Decode to catch encoded attacks like javascript%3Aalert(1)
  let decoded: string;
  try {
    decoded = decodeURIComponent(trimmed);
  } catch {
    // If decoding fails, use original (might have invalid encoding)
    decoded = trimmed;
  }

  // Normalize: lowercase for scheme checking, handle whitespace tricks
  const normalized = decoded.toLowerCase().replace(/\s/g, '');

  // Check for dangerous schemes (defense-in-depth blocklist)
  for (const scheme of DANGEROUS_URL_SCHEMES) {
    if (normalized.startsWith(scheme)) {
      return '#';
    }
  }

  // For absolute URLs, verify scheme is in allowlist
  // Protocol-relative URLs (//example.com) are allowed
  if (trimmed.includes(':') && !trimmed.startsWith('//')) {
    const schemeMatch = trimmed.match(/^([a-zA-Z][a-zA-Z0-9+.-]*:)/);
    if (schemeMatch) {
      const scheme = schemeMatch[1].toLowerCase();
      if (!ALLOWED_URL_SCHEMES.includes(scheme)) {
        return '#';
      }
    }
  }

  // Relative URLs and protocol-relative URLs are allowed
  // Fragment-only URLs (#anchor) are allowed
  return trimmed;
}

/**
 * Attributes for external links to prevent reverse tabnabbing.
 * Always include these when using target="_blank".
 */
export const EXTERNAL_LINK_REL = 'noopener noreferrer';

export function highlightNumbers(text: string): string {
  if (!text) return '';
  const result = escapeHtml(text);
  const numberPattern = /([€$£]?\d+(?:[.:,]\d+)?(?:\s*-\s*[€$£]?\d+(?:[.:,]\d+)?)?)/g;
  return result.replace(numberPattern, '<span class="expanded-number-highlight">$1</span>');
}

const CTA_KEYWORDS = ['ticket', 'buy', 'rsvp', 'register', 'book', 'get tickets', 'koop'];

export function isCTA(text: string): boolean {
  const lower = text.toLowerCase();
  return CTA_KEYWORDS.some((keyword) => lower.includes(keyword));
}

const TAG_KEYS = ['genre', 'vibe', 'style', 'type', 'category', 'tags', 'mood'];

export function isTagKey(key: string): boolean {
  return TAG_KEYS.includes(key.toLowerCase().trim());
}

export const KEY_VALUE_PATTERN = /^\*\*([^*:]+):\*\*\s*(.+)$/;

/**
 * Split pulse script markdown into header (title + intro/tags) and body (sections).
 * Splits at the first ## section header.
 *
 * @param markdown - The full pulse script markdown
 * @returns Object with `header` (content before first ##) and `body` (rest including ##)
 */
export function splitPulseScriptAtFirstSection(markdown: string): { header: string; body: string } {
  if (!markdown) {
    return { header: '', body: '' };
  }

  // Find the first ## that starts a line (section header)
  const sectionMatch = markdown.match(/^##\s+/m);
  if (!sectionMatch || sectionMatch.index === undefined) {
    // No section headers found - everything is header
    return { header: markdown, body: '' };
  }

  const splitIndex = sectionMatch.index;
  return {
    header: markdown.slice(0, splitIndex).trim(),
    body: markdown.slice(splitIndex).trim(),
  };
}
