const PREWARM_ROOT_ID = 'lp-spotify-prewarm-root';
const MAX_PREWARMED_IFRAMES = 2;

export const DEFAULT_SPOTIFY_IFRAME_ALLOW =
  'autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture';
export const DEFAULT_SPOTIFY_IFRAME_TITLE = 'Spotify player';

type PrewarmEntry = {
  iframe: HTMLIFrameElement;
  createdAtMs: number;
};

const prewarmed = new Map<string, PrewarmEntry>();

function ensurePrewarmRoot(): HTMLElement | null {
  if (typeof document === 'undefined') return null;

  const existing = document.getElementById(PREWARM_ROOT_ID);
  if (existing) return existing;

  const root = document.createElement('div');
  root.id = PREWARM_ROOT_ID;
  root.setAttribute('aria-hidden', 'true');
  // Keep iframes in the DOM (so the browser can do real work), but never visible or interactive.
  root.style.position = 'fixed';
  root.style.left = '-9999px';
  root.style.top = '0';
  root.style.width = '1px';
  root.style.height = '1px';
  root.style.overflow = 'hidden';
  root.style.pointerEvents = 'none';
  root.style.opacity = '0';

  document.body.appendChild(root);
  return root;
}

function evictIfNeeded(): void {
  while (prewarmed.size > MAX_PREWARMED_IFRAMES) {
    const oldest = prewarmed.entries().next().value as [string, PrewarmEntry] | undefined;
    if (!oldest) return;
    const [url, entry] = oldest;
    entry.iframe.remove();
    prewarmed.delete(url);
  }
}

export function prewarmSpotifyEmbedIframe(
  embedUrl: string,
  options?: { allow?: string; title?: string }
): void {
  if (!embedUrl) return;
  const root = ensurePrewarmRoot();
  if (!root) return;
  if (prewarmed.has(embedUrl)) return;

  const iframe = document.createElement('iframe');
  iframe.setAttribute('src', embedUrl);
  iframe.setAttribute('width', '1');
  iframe.setAttribute('height', '1');
  iframe.setAttribute('frameborder', '0');
  iframe.setAttribute('allow', options?.allow ?? DEFAULT_SPOTIFY_IFRAME_ALLOW);
  iframe.setAttribute('loading', 'eager');
  iframe.setAttribute('title', options?.title ?? DEFAULT_SPOTIFY_IFRAME_TITLE);

  root.appendChild(iframe);
  prewarmed.set(embedUrl, { iframe, createdAtMs: Date.now() });
  evictIfNeeded();
}

export function acquirePrewarmedSpotifyEmbedIframe(embedUrl: string): HTMLIFrameElement | null {
  const entry = prewarmed.get(embedUrl);
  if (!entry) return null;
  prewarmed.delete(embedUrl);
  // Detach from the hidden root so callers can mount it elsewhere.
  entry.iframe.remove();
  return entry.iframe;
}

export function releasePrewarmedSpotifyEmbedIframe(
  embedUrl: string,
  iframe: HTMLIFrameElement,
  options?: { allow?: string; title?: string }
): void {
  if (!embedUrl) return;
  const root = ensurePrewarmRoot();
  if (!root) return;

  // Prefer the most recently used iframe for a given URL.
  const existing = prewarmed.get(embedUrl);
  if (existing) {
    existing.iframe.remove();
    prewarmed.delete(embedUrl);
  }

  // Make it "prewarm-sized" again (kept in the DOM but never visible/interactive).
  if (iframe.getAttribute('src') !== embedUrl) {
    iframe.setAttribute('src', embedUrl);
  }
  iframe.setAttribute('width', '1');
  iframe.setAttribute('height', '1');
  iframe.setAttribute('frameborder', '0');
  iframe.setAttribute('allow', options?.allow ?? DEFAULT_SPOTIFY_IFRAME_ALLOW);
  iframe.setAttribute('loading', 'eager');
  iframe.setAttribute('title', options?.title ?? DEFAULT_SPOTIFY_IFRAME_TITLE);

  root.appendChild(iframe);
  prewarmed.set(embedUrl, { iframe, createdAtMs: Date.now() });
  evictIfNeeded();
}

export function __resetSpotifyEmbedPrewarmForTests(): void {
  prewarmed.forEach(({ iframe }) => iframe.remove());
  prewarmed.clear();

  if (typeof document !== 'undefined') {
    document.getElementById(PREWARM_ROOT_ID)?.remove();
  }
}
