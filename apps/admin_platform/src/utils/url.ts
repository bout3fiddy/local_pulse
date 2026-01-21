const ALLOWED_URL_SCHEMES = ['http:', 'https:', 'mailto:'];
const DANGEROUS_URL_SCHEMES = ['javascript:', 'data:', 'vbscript:', 'file:', 'blob:'];

export const EXTERNAL_LINK_REL = 'noopener noreferrer';

export function sanitizeUrl(url: string): string | null {
  if (!url) return null;

  const trimmed = url.trim();
  if (!trimmed) return null;

  let decoded = trimmed;
  try {
    decoded = decodeURIComponent(trimmed);
  } catch {
    decoded = trimmed;
  }

  const normalized = decoded.toLowerCase().replace(/\s/g, '');
  for (const scheme of DANGEROUS_URL_SCHEMES) {
    if (normalized.startsWith(scheme)) {
      return null;
    }
  }

  if (trimmed.includes(':') && !trimmed.startsWith('//')) {
    const schemeMatch = trimmed.match(/^([a-zA-Z][a-zA-Z0-9+.-]*:)/);
    if (schemeMatch) {
      const scheme = schemeMatch[1].toLowerCase();
      if (!ALLOWED_URL_SCHEMES.includes(scheme)) {
        return null;
      }
    }
  }

  return trimmed;
}
