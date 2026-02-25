const PRECONNECT_REL = 'preconnect';
const CROSSORIGIN_ANON = 'anonymous';

export function addPreconnect(url: string): void {
  if (typeof document === 'undefined') {
    return;
  }

  const href = normalizeUrl(url);
  if (!href) {
    return;
  }

  const existing = document.querySelector(`link[rel="${PRECONNECT_REL}"][href="${href}"]`);
  if (existing) {
    return;
  }

  const link = document.createElement('link');
  link.rel = PRECONNECT_REL;
  link.href = href;
  link.crossOrigin = CROSSORIGIN_ANON;
  document.head.appendChild(link);
}

function normalizeUrl(url: string): string | null {
  try {
    const parsed = new URL(url);
    return parsed.origin;
  } catch {
    // Safe to ignore malformed URLs because preconnect is a performance hint only.
    return null;
  }
}
