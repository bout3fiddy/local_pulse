import {
  extractAppIdFromScripts,
  extractInfoApiMedia,
  extractMediaIdFromHtml,
} from './ig-info-api';
import { normalizePostUrl, selectMediaPayload } from './media-selection';
import { decodeScriptUrl, extractPosterFilename, findVideoUrlInHtml } from './url-utils';

type IngestResponse = {
  ok?: boolean;
  error?: string;
  run?: { idempotencyHit?: boolean };
  manualOpened?: boolean;
};

type MediaPayload = {
  mediaUrl: string;
  filename: string;
  mediaType: 'image' | 'video';
  posterUrl?: string | null;
  fallbackMediaUrl?: string | null;
};

type Metadata = {
  post_url: string | null;
  post_id: string | null;
  account_handle: string | null;
  account_url: string | null;
  timestamp_iso: string | null;
  location_name: string | null;
  location_url: string | null;
  caption_text: string | null;
  hashtags: string[] | null;
  mentions: string[] | null;
  tagged_accounts: string[] | null;
};

const OVERLAY_CLASS = 'lp-overlay-root';
const BUTTON_CLASS = 'lp-overlay-button';
const STATUS_CLASS = 'lp-overlay-status';
const MIN_IMAGE_SIZE = 200;
const MAX_SNAPSHOT_CHARS = 12000;
const MAX_SNAPSHOTS = 5;

type DebugSettings = {
  debugDomSnapshot: boolean;
  debugMediaFetch: boolean;
};

let debugSettingsPromise: Promise<DebugSettings> | null = null;
let performanceObserverStarted = false;
let latestVideoResourceUrl: string | null = null;
let latestVideoFallbackUrl: string | null = null;
const shortcodeMediaCache = new Map<string, { videoUrl?: string; imageUrl?: string }>();
const infoApiMediaCache = new Map<string, { videoUrl?: string; imageUrl?: string }>();
let cachedAppId: string | null = null;

function getChromeApi() {
  return globalThis.chrome || null;
}

function getRuntimeApi() {
  const chromeApi = getChromeApi();
  if (chromeApi?.runtime?.sendMessage) {
    return chromeApi.runtime;
  }
  const browserApi = (globalThis as { browser?: typeof chrome }).browser;
  if (browserApi?.runtime?.sendMessage) {
    return browserApi.runtime;
  }
  return null;
}

function getStorageArea() {
  const chromeApi = getChromeApi();
  if (!chromeApi?.storage) return null;
  return chromeApi.storage.sync || chromeApi.storage.local || null;
}

function loadDebugSettings(): Promise<DebugSettings> {
  if (!debugSettingsPromise) {
    debugSettingsPromise = new Promise((resolve) => {
      const storage = getStorageArea();
      if (!storage) {
        resolve({ debugDomSnapshot: false, debugMediaFetch: false });
        return;
      }
      storage.get({ debugDomSnapshot: false, debugMediaFetch: false }, (items) => {
        const payload = items as { debugDomSnapshot?: boolean; debugMediaFetch?: boolean };
        resolve({
          debugDomSnapshot: Boolean(payload?.debugDomSnapshot),
          debugMediaFetch: Boolean(payload?.debugMediaFetch),
        });
      });
    });
  }
  return debugSettingsPromise;
}

function sanitizeSnapshot(article: HTMLElement): string {
  const clone = article.cloneNode(true) as HTMLElement;
  const walker = document.createTreeWalker(clone, NodeFilter.SHOW_TEXT);
  const textNodes: Node[] = [];
  while (walker.nextNode()) {
    textNodes.push(walker.currentNode);
  }
  textNodes.forEach((node) => {
    node.textContent = '';
  });
  clone.querySelectorAll('img').forEach((img) => {
    img.removeAttribute('src');
    img.removeAttribute('srcset');
    img.removeAttribute('alt');
  });
  const html = clone.outerHTML || '';
  if (html.length <= MAX_SNAPSHOT_CHARS) {
    return html;
  }
  return `${html.slice(0, MAX_SNAPSHOT_CHARS)}…`;
}

function storeDomSnapshot(snapshot: Record<string, unknown>): Promise<void> {
  return new Promise((resolve) => {
    const chromeApi = getChromeApi();
    if (!chromeApi?.storage?.local) {
      resolve();
      return;
    }
    chromeApi.storage.local.get({ domSnapshots: [] }, (items) => {
      const existing = Array.isArray((items as { domSnapshots?: unknown[] })?.domSnapshots)
        ? (items as { domSnapshots?: unknown[] }).domSnapshots || []
        : [];
      const nextSnapshots = [snapshot, ...existing].slice(0, MAX_SNAPSHOTS);
      chromeApi.storage.local.set({ domSnapshots: nextSnapshots }, () => resolve());
    });
  });
}

async function recordDomSnapshot(article: HTMLElement, metadata: Metadata | null): Promise<void> {
  const enabled = (await loadDebugSettings()).debugDomSnapshot;
  if (!enabled) return;
  const snapshot = {
    captured_at: new Date().toISOString(),
    page_url: window.location.href,
    post_url: metadata?.post_url || null,
    post_id: metadata?.post_id || null,
    account_handle: metadata?.account_handle || null,
    html: sanitizeSnapshot(article),
  };
  await storeDomSnapshot(snapshot);
}

function isVisible(element: HTMLElement | null): boolean {
  if (!element) return false;
  const rect = element.getBoundingClientRect();
  const fallbackWidth =
    element instanceof HTMLImageElement
      ? element.naturalWidth
      : element instanceof HTMLVideoElement
      ? element.videoWidth
      : 0;
  const fallbackHeight =
    element instanceof HTMLImageElement
      ? element.naturalHeight
      : element instanceof HTMLVideoElement
      ? element.videoHeight
      : 0;
  const width = rect.width || fallbackWidth;
  const height = rect.height || fallbackHeight;
  return width >= MIN_IMAGE_SIZE && height >= MIN_IMAGE_SIZE;
}

function resolveSrcset(srcset: string): string | null {
  if (!srcset) return null;
  const candidate = srcset.split(',')[0]?.trim().split(' ')[0]?.trim();
  return candidate || null;
}

function resolveImageSource(image: HTMLImageElement): string | null {
  return (
    image.currentSrc ||
    image.src ||
    resolveSrcset(image.srcset) ||
    image.getAttribute('src')
  );
}

function isHttpUrl(value: string | null): boolean {
  if (!value) return false;
  return value.startsWith('http://') || value.startsWith('https://');
}

function looksLikeVideoUrl(value: string | null): boolean {
  if (!isHttpUrl(value)) return false;
  return (
    value.includes('.mp4') ||
    value.includes('.m4v') ||
    value.includes('/video') ||
    value.includes('fbcdn.net')
  );
}

function looksLikeImageUrl(value: string | null): boolean {
  if (!isHttpUrl(value)) return false;
  return (
    value.includes('.jpg') ||
    value.includes('.jpeg') ||
    value.includes('.png') ||
    value.includes('.webp') ||
    value.includes('fbcdn.net')
  );
}

function extractMetaContent(selectors: string[]): string | null {
  for (const selector of selectors) {
    const meta = document.querySelector(selector) as HTMLMetaElement | null;
    const content = meta?.content?.trim();
    if (content && isHttpUrl(content)) {
      return content;
    }
  }
  return null;
}

function extractPreloadHref(selectors: string[]): string | null {
  for (const selector of selectors) {
    const link = document.querySelector(selector) as HTMLLinkElement | null;
    const href = link?.href?.trim();
    if (href && isHttpUrl(href)) {
      return href;
    }
  }
  return null;
}

function findStringByKeys(value: unknown, keys: string[], maxDepth = 3): string | null {
  if (maxDepth < 0) return null;
  if (typeof value === 'string') {
    return null;
  }
  if (Array.isArray(value)) {
    for (const item of value) {
      const found = findStringByKeys(item, keys, maxDepth - 1);
      if (found) return found;
    }
    return null;
  }
  if (value && typeof value === 'object') {
    const record = value as Record<string, unknown>;
    for (const key of keys) {
      const raw = record[key];
      if (typeof raw === 'string') {
        return raw;
      }
      if (raw && typeof raw === 'object') {
        const nested = findStringByKeys(raw, keys, maxDepth - 1);
        if (nested) return nested;
      }
    }
    for (const entry of Object.values(record)) {
      const nested = findStringByKeys(entry, keys, maxDepth - 1);
      if (nested) return nested;
    }
  }
  return null;
}

type DocumentMediaUrls = {
  videoUrl?: string;
  videoFallbackUrl?: string;
  imageUrl?: string;
};

function extractStructuredMediaUrls(): { videoUrl?: string; imageUrl?: string } {
  const scripts = Array.from(
    document.querySelectorAll('script[type="application/ld+json"]')
  ) as HTMLScriptElement[];
  for (const script of scripts) {
    const raw = script.textContent?.trim();
    if (!raw) continue;
    try {
      const data = JSON.parse(raw) as unknown;
      const videoCandidate = findStringByKeys(data, ['contentUrl', 'video', 'embedUrl']);
      if (looksLikeVideoUrl(videoCandidate)) {
        const imageCandidate = findStringByKeys(data, ['thumbnailUrl', 'image']);
        return {
          videoUrl: videoCandidate || undefined,
          imageUrl: looksLikeImageUrl(imageCandidate) ? imageCandidate : undefined,
        };
      }
      const imageCandidate = findStringByKeys(data, ['thumbnailUrl', 'image', 'contentUrl']);
      if (looksLikeImageUrl(imageCandidate)) {
        return { imageUrl: imageCandidate || undefined };
      }
    } catch {
      // Ignore JSON parse errors.
    }
  }
  return {};
}

function parseImgIndex(postUrl: string | null): number | null {
  if (!postUrl) return null;
  try {
    const url = new URL(postUrl);
    const raw = url.searchParams.get('img_index');
    if (!raw) return null;
    const index = Number(raw);
    if (Number.isNaN(index) || index <= 0) return null;
    return index - 1;
  } catch {
    return null;
  }
}

function getAppId(): string | null {
  if (cachedAppId) return cachedAppId;
  const scripts = Array.from(
    document.querySelectorAll('body > script')
  ) as HTMLScriptElement[];
  const text = scripts.map((script) => script.textContent || '');
  cachedAppId = extractAppIdFromScripts(text);
  return cachedAppId;
}

async function fetchInfoApiMediaUrls(
  postId: string,
  postUrl: string | null
): Promise<{ videoUrl?: string; imageUrl?: string }> {
  const imgIndex = parseImgIndex(postUrl);
  const cacheKey = `${postId}:${imgIndex ?? 0}`;
  if (infoApiMediaCache.has(cacheKey)) {
    return infoApiMediaCache.get(cacheKey) || {};
  }
  const appId = getAppId();
  if (!appId) return {};
  const canonical = normalizePostUrl(postUrl) || `https://www.instagram.com/p/${postId}/`;
  let mediaId: string | null = null;
  try {
    const resp = await fetch(canonical, {
      credentials: 'include',
      cache: 'no-store',
    });
    if (resp.ok) {
      const html = await resp.text();
      mediaId = extractMediaIdFromHtml(html);
    }
  } catch {
    mediaId = null;
  }
  if (!mediaId) return {};

  try {
    const resp = await fetch(`https://i.instagram.com/api/v1/media/${mediaId}/info/`, {
      // Uses the browser’s logged-in session via cookies.
      // Alternatives: use a dedicated dev account session or proxy via backend; avoid persisting cookies in extension storage.
      credentials: 'include',
      cache: 'no-store',
      headers: {
        Accept: '*/*',
        'X-IG-App-ID': appId,
      },
    });
    if (!resp.ok) return {};
    const payload = (await resp.json()) as unknown;
    const media = extractInfoApiMedia(payload, imgIndex);
    if (media.videoUrl || media.imageUrl) {
      infoApiMediaCache.set(cacheKey, media);
      return media;
    }
  } catch {
    return {};
  }
  return {};
}

async function fetchHtmlVideoUrl(
  postUrl: string | null,
  posterUrl: string | null
): Promise<string | null> {
  if (!postUrl) return null;
  const posterFilename = extractPosterFilename(posterUrl);
  if (!posterFilename) return null;
  const canonical = normalizePostUrl(postUrl) || postUrl;
  try {
    const resp = await fetch(canonical, {
      credentials: 'include',
      cache: 'no-store',
    });
    if (!resp.ok) return null;
    const html = await resp.text();
    const url = findVideoUrlInHtml(html, posterFilename);
    return looksLikeVideoUrl(url) ? url : null;
  } catch {
    return null;
  }
}

function buildShortcodeEndpoints(shortcode: string, postUrl: string | null): string[] {
  const path = postUrl?.includes('/reel/') ? 'reel' : 'p';
  const altPath = path === 'p' ? 'reel' : 'p';
  const base = 'https://www.instagram.com';
  return [
    `${base}/${path}/${shortcode}/?__a=1&__d=dis`,
    `${base}/${path}/${shortcode}/?__a=1`,
    `${base}/${altPath}/${shortcode}/?__a=1&__d=dis`,
    `${base}/${altPath}/${shortcode}/?__a=1`,
  ];
}

function selectLargest<T extends { width?: number; height?: number }>(
  candidates: T[],
  urlKey: 'url' | 'src'
): string | null {
  const valid = candidates.filter((candidate) => {
    const url = candidate?.[urlKey];
    return typeof url === 'string' && isHttpUrl(url);
  });
  if (!valid.length) return null;
  const best = valid.reduce((current, next) => {
    const currentArea = (current.width || 0) * (current.height || 0);
    const nextArea = (next.width || 0) * (next.height || 0);
    return nextArea >= currentArea ? next : current;
  });
  return (best as { [key: string]: string })[urlKey];
}

function extractShortcodeMedia(payload: unknown): Record<string, unknown> | null {
  const record = payload as Record<string, unknown> | null;
  if (!record) return null;
  const graphql = record['graphql'] as Record<string, unknown> | undefined;
  if (graphql?.['shortcode_media']) {
    return graphql['shortcode_media'] as Record<string, unknown>;
  }
  const data = record['data'] as Record<string, unknown> | undefined;
  if (data?.['shortcode_media']) {
    return data['shortcode_media'] as Record<string, unknown>;
  }
  if (data?.['xdt_shortcode_media']) {
    return data['xdt_shortcode_media'] as Record<string, unknown>;
  }
  const items = record['items'] as unknown[] | undefined;
  if (items && items[0] && typeof items[0] === 'object') {
    return items[0] as Record<string, unknown>;
  }
  return null;
}

function selectCarouselNode(
  media: Record<string, unknown>,
  imgIndex: number | null
): Record<string, unknown> {
  const sidecar = media['edge_sidecar_to_children'] as Record<string, unknown> | undefined;
  const edges = (sidecar?.['edges'] as Record<string, unknown>[]) || [];
  if (edges.length) {
    const index = imgIndex ?? 0;
    const edge = edges[Math.min(Math.max(index, 0), edges.length - 1)] || edges[0];
    return (edge?.['node'] as Record<string, unknown>) || media;
  }
  const carousel = media['carousel_media'] as Record<string, unknown>[] | undefined;
  if (carousel && carousel.length) {
    const index = imgIndex ?? 0;
    return carousel[Math.min(Math.max(index, 0), carousel.length - 1)] || carousel[0];
  }
  return media;
}

function extractMediaFromShortcodePayload(
  payload: unknown,
  imgIndex: number | null
): { videoUrl?: string; imageUrl?: string } {
  const media = extractShortcodeMedia(payload);
  if (!media) return {};
  const node = selectCarouselNode(media, imgIndex);
  const isVideo = Boolean(node['is_video']);
  let videoUrl: string | null = null;
  let imageUrl: string | null = null;

  if (typeof node['video_url'] === 'string') {
    videoUrl = node['video_url'] as string;
  }
  const videoVersions = node['video_versions'] as Record<string, unknown>[] | undefined;
  if (!videoUrl && videoVersions) {
    videoUrl = selectLargest(videoVersions, 'url');
  }

  if (typeof node['display_url'] === 'string') {
    imageUrl = node['display_url'] as string;
  }
  const displayResources = node['display_resources'] as Record<string, unknown>[] | undefined;
  if (!imageUrl && displayResources) {
    imageUrl = selectLargest(displayResources, 'src');
  }
  const imageVersions = node['image_versions2'] as Record<string, unknown> | undefined;
  const candidates = imageVersions?.['candidates'] as Record<string, unknown>[] | undefined;
  if (!imageUrl && candidates) {
    imageUrl = selectLargest(candidates, 'url');
  }
  if (!imageUrl && typeof node['thumbnail_src'] === 'string') {
    imageUrl = node['thumbnail_src'] as string;
  }
  if (!imageUrl && typeof node['thumbnail_url'] === 'string') {
    imageUrl = node['thumbnail_url'] as string;
  }

  return {
    videoUrl: isVideo && looksLikeVideoUrl(videoUrl) ? videoUrl || undefined : undefined,
    imageUrl: looksLikeImageUrl(imageUrl) ? imageUrl || undefined : undefined,
  };
}

async function fetchShortcodeMediaUrls(
  shortcode: string,
  postUrl: string | null
): Promise<{ videoUrl?: string; imageUrl?: string }> {
  if (shortcodeMediaCache.has(shortcode)) {
    return shortcodeMediaCache.get(shortcode) || {};
  }
  const imgIndex = parseImgIndex(postUrl);
  for (const endpoint of buildShortcodeEndpoints(shortcode, postUrl)) {
    try {
      const response = await fetch(endpoint, {
        credentials: 'include',
        cache: 'no-store',
        headers: { accept: 'application/json' },
      });
      if (!response.ok) continue;
      const text = await response.text();
      if (!text) continue;
      const payload = JSON.parse(text) as unknown;
      const media = extractMediaFromShortcodePayload(payload, imgIndex);
      if (media.videoUrl || media.imageUrl) {
        shortcodeMediaCache.set(shortcode, media);
        return media;
      }
    } catch {
      continue;
    }
  }
  return {};
}

function updateLatestVideoResource(url: string): void {
  const { primary, fallback } = stripRangeParams(url);
  latestVideoResourceUrl = primary;
  latestVideoFallbackUrl = fallback || null;
}

function startPerformanceObserver(): void {
  if (performanceObserverStarted) return;
  performanceObserverStarted = true;
  if (typeof PerformanceObserver === 'undefined') return;
  try {
    const observer = new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        if (looksLikeVideoUrl(entry.name)) {
          updateLatestVideoResource(entry.name);
        }
      }
    });
    observer.observe({ type: 'resource', buffered: true });
  } catch {
    // Ignore observer failures.
  }
}

function extractScriptMediaUrls(): { videoUrl?: string; imageUrl?: string } {
  const scripts = Array.from(document.querySelectorAll('script')) as HTMLScriptElement[];
  let videoUrl: string | undefined;
  let imageUrl: string | undefined;
  const keyPatterns = [
    'video_url',
    'playable_url_quality_hd',
    'playable_url',
    'contentUrl',
  ];
  const imageKeys = ['display_url', 'thumbnail_url', 'thumbnail_src', 'image'];

  for (const script of scripts) {
    const text = script.textContent;
    if (!text || (!text.includes('video_url') && !text.includes('playable_url'))) {
      continue;
    }
    for (const key of keyPatterns) {
      const match = text.match(new RegExp(`"${key}"\\s*:\\s*"(https?:\\\\/\\\\/[^"]+)"`));
      if (match?.[1]) {
        const decoded = decodeScriptUrl(match[1]);
        if (looksLikeVideoUrl(decoded)) {
          videoUrl = decoded;
          break;
        }
      }
    }
    if (videoUrl) break;
  }

  for (const script of scripts) {
    const text = script.textContent;
    if (!text || (!text.includes('display_url') && !text.includes('thumbnail'))) {
      continue;
    }
    for (const key of imageKeys) {
      const match = text.match(new RegExp(`"${key}"\\s*:\\s*"(https?:\\\\/\\\\/[^"]+)"`));
      if (match?.[1]) {
        const decoded = decodeScriptUrl(match[1]);
        if (looksLikeImageUrl(decoded)) {
          imageUrl = decoded;
          break;
        }
      }
    }
    if (imageUrl) break;
  }

  if (!videoUrl || !imageUrl) {
    for (const script of scripts) {
      const text = script.textContent;
      if (!text) continue;
      const normalized = text.replace(/\\\//g, '/');
      const matches = normalized.match(/https?:\/\/[^"\s]+/g);
      if (!matches) continue;
      for (const raw of matches) {
        const decoded = decodeScriptUrl(raw);
        if (!videoUrl && looksLikeVideoUrl(decoded)) {
          videoUrl = decoded;
        }
        if (!imageUrl && looksLikeImageUrl(decoded)) {
          imageUrl = decoded;
        }
        if (videoUrl && imageUrl) break;
      }
      if (videoUrl && imageUrl) break;
    }
  }

  return { videoUrl, imageUrl };
}

function stripRangeParams(
  url: string
): { primary: string; fallback?: string } {
  try {
    const parsed = new URL(url);
    const hasRange =
      parsed.searchParams.has('bytestart') || parsed.searchParams.has('byteend');
    if (!hasRange) return { primary: url };
    const fallback = url;
    parsed.searchParams.delete('bytestart');
    parsed.searchParams.delete('byteend');
    const primary = parsed.toString();
    if (primary === fallback) return { primary };
    return { primary, fallback };
  } catch {
    return { primary: url };
  }
}

function extractPerformanceMediaUrls(): { videoUrl?: string; videoFallbackUrl?: string } {
  if (latestVideoResourceUrl) {
    return {
      videoUrl: latestVideoResourceUrl,
      videoFallbackUrl: latestVideoFallbackUrl || undefined,
    };
  }
  if (typeof performance === 'undefined' || !performance.getEntriesByType) return {};
  const entries = performance.getEntriesByType('resource') as PerformanceResourceTiming[];
  if (!entries?.length) return {};
  const videoEntries = entries.filter((entry) => looksLikeVideoUrl(entry.name));
  if (!videoEntries.length) return {};
  const preferred = videoEntries.filter((entry) => entry.initiatorType === 'video');
  const candidates = preferred.length ? preferred : videoEntries;
  const best = candidates.reduce((current, entry) => {
    if (!current) return entry;
    const currentScore =
      (current.transferSize || current.encodedBodySize || 0) + current.responseEnd;
    const entryScore =
      (entry.transferSize || entry.encodedBodySize || 0) + entry.responseEnd;
    return entryScore >= currentScore ? entry : current;
  }, candidates[0]);
  const { primary, fallback } = stripRangeParams(best.name);
  updateLatestVideoResource(best.name);
  return { videoUrl: primary, videoFallbackUrl: fallback };
}

function extractDocumentMediaUrls(): DocumentMediaUrls {
  const ogVideo =
    extractMetaContent([
      'meta[property="og:video:secure_url"]',
      'meta[property="og:video:url"]',
      'meta[property="og:video"]',
    ]) ||
    extractPreloadHref(['link[rel="preload"][as="video"]']) ||
    undefined;
  const ogImage =
    extractMetaContent([
      'meta[property="og:image:secure_url"]',
      'meta[property="og:image"]',
    ]) ||
    extractPreloadHref(['link[rel="preload"][as="image"]']) ||
    undefined;
  const structured = extractStructuredMediaUrls();
  const scriptMedia = extractScriptMediaUrls();
  const perfMedia = extractPerformanceMediaUrls();
  const videoUrl =
    (looksLikeVideoUrl(structured.videoUrl) && structured.videoUrl) ||
    (looksLikeVideoUrl(scriptMedia.videoUrl) && scriptMedia.videoUrl) ||
    (looksLikeVideoUrl(perfMedia.videoUrl) && perfMedia.videoUrl) ||
    ogVideo;
  const imageUrl =
    (looksLikeImageUrl(structured.imageUrl) && structured.imageUrl) ||
    (looksLikeImageUrl(scriptMedia.imageUrl) && scriptMedia.imageUrl) ||
    ogImage;
  const videoFallbackUrl =
    perfMedia.videoFallbackUrl && perfMedia.videoFallbackUrl !== videoUrl
      ? perfMedia.videoFallbackUrl
      : undefined;
  return { videoUrl, videoFallbackUrl, imageUrl };
}

type MediaElement = HTMLImageElement | HTMLVideoElement;

function findPrimaryImage(article: HTMLElement): HTMLImageElement | null {
  const images = Array.from(article.querySelectorAll('img'));
  const candidates = images.filter((img) => {
    if (!img) return false;
    const source = resolveImageSource(img);
    if (!source) return false;
    if (img.alt && img.alt.toLowerCase().includes('profile')) return false;
    return isVisible(img);
  });
  if (candidates.length === 0) return null;
  return candidates.reduce((largest, current) => {
    const largestRect = largest.getBoundingClientRect();
    const currentRect = current.getBoundingClientRect();
    return currentRect.width * currentRect.height > largestRect.width * largestRect.height
      ? current
      : largest;
  });
}

function findPrimaryMedia(article: HTMLElement): MediaElement | null {
  const videos = Array.from(article.querySelectorAll('video'));
  const candidate = videos.find((video) => {
    if (!video) return false;
    if (!video.poster && !video.currentSrc && !video.src) return false;
    return isVisible(video);
  });
  if (candidate && (candidate.currentSrc || candidate.src)) {
    return candidate;
  }
  const image = findPrimaryImage(article);
  if (image) return image;
  return candidate || null;
}

function getOverlayContainer(element: MediaElement, article: HTMLElement): HTMLElement | null {
  const elementRect = element.getBoundingClientRect();
  let current = element.parentElement;
  let candidate: HTMLElement | null = null;

  while (current && current !== article) {
    const rect = current.getBoundingClientRect();
    if (rect.width >= elementRect.width && rect.height >= elementRect.height) {
      const widthRatio = rect.width / Math.max(1, elementRect.width);
      const heightRatio = rect.height / Math.max(1, elementRect.height);
      if (widthRatio <= 1.6 && heightRatio <= 1.6) {
        candidate = current;
        break;
      }
    }
    current = current.parentElement;
  }

  const container = candidate || element.parentElement || article;
  if (!container) return null;
  const style = window.getComputedStyle(container);
  if (style.position === 'static') {
    container.style.position = 'relative';
  }
  return container;
}

function extractPostUrl(article: HTMLElement): string | null {
  const links = Array.from(
    article.querySelectorAll('a[href*="/p/"], a[href*="/reel/"]')
  ) as HTMLAnchorElement[];
  for (const link of links) {
    const normalized = normalizePostUrl(link.href);
    if (normalized) return normalized;
  }
  return null;
}

function extractPostId(postUrl: string | null): string | null {
  if (!postUrl) return null;
  try {
    const url = new URL(postUrl);
    const parts = url.pathname.split('/').filter(Boolean);
    return parts.length >= 2 ? parts[1] : null;
  } catch {
    return null;
  }
}

function extractAccount(article: HTMLElement): { handle: string | null; url: string | null } {
  const header = article.querySelector('header');
  if (!header) return { handle: null, url: null };
  const link = Array.from(header.querySelectorAll('a')).find((anchor) => {
    if (!anchor.href) return false;
    const href = anchor.getAttribute('href') || '';
    return href.startsWith('/') && !href.includes('/p/') && !href.includes('/reel/');
  }) as HTMLAnchorElement | undefined;
  if (!link) return { handle: null, url: null };
  const url = link.href;
  const handle = link.getAttribute('href')?.split('/').filter(Boolean)[0] || null;
  return { handle, url };
}

function expandCaption(article: HTMLElement): void {
  const moreButtons = Array.from(article.querySelectorAll('button, span'));
  const target = moreButtons.find((el) => {
    const text = el.textContent?.trim().toLowerCase();
    return text === 'more' || text === 'see more';
  });
  if (target) {
    (target as HTMLElement).click();
  }
}

function extractCaption(article: HTMLElement): string | null {
  const commentList = article.querySelector('ul');
  if (!commentList) return null;
  const firstItem = commentList.querySelector('li');
  if (!firstItem) return null;
  const captionSpan = firstItem.querySelector('span[dir="auto"]');
  const text = captionSpan?.textContent?.trim();
  return text || null;
}

function extractHashtags(text: string | null): string[] | null {
  if (!text) return null;
  const tags = Array.from(text.matchAll(/#([\p{L}\p{N}_]+)/gu)).map((match) => match[1]);
  return tags.length ? Array.from(new Set(tags)) : null;
}

function extractMentions(text: string | null): string[] | null {
  if (!text) return null;
  const tags = Array.from(text.matchAll(/@([\p{L}\p{N}._]+)/gu)).map((match) => match[1]);
  return tags.length ? Array.from(new Set(tags)) : null;
}

async function extractTaggedAccounts(
  article: HTMLElement,
  accountHandle: string | null
): Promise<string[] | null> {
  const tagButton = Array.from(article.querySelectorAll('button')).find((button) => {
    const label = button.getAttribute('aria-label') || '';
    return label.toLowerCase().includes('tag');
  });
  if (tagButton) {
    try {
      (tagButton as HTMLElement).click();
      await new Promise((resolve) => setTimeout(resolve, 250));
    } catch {
      // Ignore tag toggle failures.
    }
  }
  const tagLinks = Array.from(article.querySelectorAll('a'))
    .map((anchor) => anchor.getAttribute('href') || '')
    .filter((href) => href.startsWith('/') && href.split('/').filter(Boolean).length === 1);
  const tags = tagLinks
    .map((href) => href.replace(/\//g, ''))
    .filter(Boolean)
    .filter((tag) => (accountHandle ? tag.toLowerCase() !== accountHandle.toLowerCase() : true));
  return tags.length ? Array.from(new Set(tags)) : null;
}

async function extractMetadata(article: HTMLElement): Promise<Metadata> {
  expandCaption(article);
  const postUrl = extractPostUrl(article);
  const postId = extractPostId(postUrl);
  const { handle, url } = extractAccount(article);
  const timeEl = article.querySelector('time');
  const timestampIso = timeEl?.getAttribute('datetime') || null;
  const locationLink = article.querySelector('a[href*="/locations/"]') as HTMLAnchorElement | null;
  const locationName = locationLink?.textContent?.trim() || null;
  const locationUrl = locationLink?.href || null;
  const captionText = extractCaption(article);
  const hashtags = extractHashtags(captionText);
  const mentions = extractMentions(captionText);
  const taggedAccounts = await extractTaggedAccounts(article, handle);

  return {
    post_url: postUrl,
    post_id: postId,
    account_handle: handle,
    account_url: url,
    timestamp_iso: timestampIso,
    location_name: locationName,
    location_url: locationUrl,
    caption_text: captionText,
    hashtags,
    mentions,
    tagged_accounts: taggedAccounts,
  };
}

async function fetchMediaPayload(
  article: HTMLElement,
  mediaEl: MediaElement | null,
  postUrl: string | null,
  postId: string | null
): Promise<MediaPayload | null> {
  const documentMedia = extractDocumentMediaUrls();
  let videoSrc: string | null = null;
  let posterSrc: string | null = null;
  let imageSrc: string | null = null;

  if (mediaEl instanceof HTMLVideoElement) {
    const sourceEl = mediaEl.querySelector('source');
    const rawVideoSrc =
      mediaEl.currentSrc || mediaEl.src || sourceEl?.src || sourceEl?.getAttribute('src') || null;
    if (rawVideoSrc && !rawVideoSrc.startsWith('blob:') && looksLikeVideoUrl(rawVideoSrc)) {
      videoSrc = rawVideoSrc;
    }
    posterSrc = mediaEl.poster || documentMedia.imageUrl || null;
  } else if (mediaEl instanceof HTMLImageElement) {
    const rawImageSrc = resolveImageSource(mediaEl);
    if (looksLikeImageUrl(rawImageSrc)) {
      imageSrc = rawImageSrc;
    }
  }

  if (!imageSrc) {
    const fallbackImage = findPrimaryImage(article);
    const fallbackSrc = fallbackImage ? resolveImageSource(fallbackImage) : null;
    if (looksLikeImageUrl(fallbackSrc)) {
      imageSrc = fallbackSrc;
    }
  }

  const infoMedia = postId ? await fetchInfoApiMediaUrls(postId, postUrl) : {};
  const shortcodeMedia = postId ? await fetchShortcodeMediaUrls(postId, postUrl) : {};
  const posterCandidate =
    posterSrc || infoMedia.imageUrl || shortcodeMedia.imageUrl || documentMedia.imageUrl || imageSrc || null;
  const htmlVideoUrl = await fetchHtmlVideoUrl(postUrl, posterCandidate);
  const combinedMedia = {
    videoUrl: infoMedia.videoUrl || shortcodeMedia.videoUrl || htmlVideoUrl,
    imageUrl: infoMedia.imageUrl || shortcodeMedia.imageUrl,
  };

  const selection = selectMediaPayload({
    videoSrc,
    posterSrc,
    imageSrc,
    documentMedia,
    shortcodeMedia: combinedMedia,
  });
  if (!selection) return null;
  return {
    ...selection,
    filename: selection.mediaType === 'video' ? 'poster.mp4' : 'poster.jpg',
  };
}

function normalizeRuntimeError(error: unknown): string {
  const message =
    error instanceof Error
      ? error.message
      : typeof error === 'object' && error && 'message' in error
        ? String((error as { message?: unknown }).message)
        : String(error);
  if (message.includes('Extension context invalidated')) {
    return 'Extension reloaded. Refresh the page.';
  }
  if (message.toLowerCase().includes('message port closed')) {
    return 'Extension disconnected. Refresh the page.';
  }
  return message;
}

function sendMessage<T = unknown>(message: Record<string, unknown>): Promise<T> {
  return new Promise((resolve) => {
    const runtime = getRuntimeApi();
    if (!runtime) {
      resolve({ ok: false, error: 'Extension runtime unavailable' } as T);
      return;
    }
    try {
      runtime.sendMessage(message, (response) => {
        if (runtime.lastError) {
          resolve({ ok: false, error: normalizeRuntimeError(runtime.lastError) } as T);
          return;
        }
        resolve(response as T);
      });
    } catch (error) {
      resolve({ ok: false, error: normalizeRuntimeError(error) } as T);
    }
  });
}

function setButtonState(button: HTMLButtonElement | null, state?: string, label?: string): void {
  if (!button) return;
  if (state) {
    button.dataset.state = state;
  } else {
    delete button.dataset.state;
  }
  if (label) {
    button.textContent = label;
  }
}

async function handleIngest(
  article: HTMLElement,
  button?: HTMLButtonElement | null
): Promise<IngestResponse> {
  setButtonState(button || null, 'loading', 'Ingesting…');
  if (button) {
    button.disabled = true;
  }
  try {
    const metadata = await extractMetadata(article);
    await recordDomSnapshot(article, metadata);
    const mediaEl = findPrimaryMedia(article);
    const mediaPayload = await fetchMediaPayload(
      article,
      mediaEl,
      metadata?.post_url || null,
      metadata?.post_id || null
    );
    if (!mediaPayload) {
      setButtonState(button || null, 'error', 'No media');
      if (button) {
        button.disabled = false;
      }
      return { ok: false, error: 'No media found' };
    }
    if (metadata?.post_id) {
      const suffix = mediaPayload.mediaType === 'video' ? 'mp4' : 'jpg';
      mediaPayload.filename = `poster-${metadata.post_id}.${suffix}`;
    }

    const debugSettings = await loadDebugSettings();
    if (debugSettings.debugMediaFetch) {
      void diagnoseMediaFetch(metadata, mediaPayload);
    }

    const response = await sendMessage<IngestResponse>({
      type: 'ingest',
      payload: {
        ...mediaPayload,
        metadata,
      },
    });

    if (!response || !response.ok) {
      const errorLabel = response?.error ? response.error.slice(0, 24) : 'Failed';
      setButtonState(button || null, 'error', errorLabel);
      if (button) {
        button.disabled = false;
      }
      return response || { ok: false, error: errorLabel };
    }

    if (response.manualOpened) {
      setButtonState(button || null, 'success', 'Opened');
      if (button) {
        button.disabled = false;
      }
      return response;
    }

    if (response.run?.idempotencyHit) {
      setButtonState(button || null, 'duplicate', 'Already ingested');
      if (button) {
        button.disabled = false;
      }
      return response;
    }

    setButtonState(button || null, 'queued', 'Queued');
    if (button) {
      button.disabled = false;
    }
    return response;
  } catch (error) {
    const errorLabel = normalizeRuntimeError(error).slice(0, 24) || 'Failed';
    setButtonState(button || null, 'error', errorLabel);
    if (button) {
      button.disabled = false;
    }
    return { ok: false, error: errorLabel };
  }
}

async function collectDiagnosticCandidates(
  mediaPayload: MediaPayload,
  postUrl: string | null,
  postId: string | null
): Promise<{ label: string; url: string }[]> {
  const candidates: { label: string; url: string }[] = [];
  const pushCandidate = (label: string, url?: string | null) => {
    if (!url) return;
    if (!candidates.some((candidate) => candidate.url === url)) {
      candidates.push({ label, url });
    }
  };

  const documentMedia = extractDocumentMediaUrls();
  pushCandidate('selected', mediaPayload.mediaUrl);
  pushCandidate('fallback', mediaPayload.fallbackMediaUrl || null);
  pushCandidate('poster', mediaPayload.posterUrl || null);
  pushCandidate('doc:video', documentMedia.videoUrl || null);
  pushCandidate('doc:videoFallback', documentMedia.videoFallbackUrl || null);
  pushCandidate('doc:image', documentMedia.imageUrl || null);

  if (postId) {
    const infoMedia = await fetchInfoApiMediaUrls(postId, postUrl);
    const htmlVideoUrl = await fetchHtmlVideoUrl(
      postUrl,
      mediaPayload.posterUrl || documentMedia.imageUrl || null
    );
    const shortcodeMedia = await fetchShortcodeMediaUrls(postId, postUrl);
    pushCandidate('info:video', infoMedia.videoUrl || null);
    pushCandidate('info:image', infoMedia.imageUrl || null);
    pushCandidate('html:video', htmlVideoUrl || null);
    pushCandidate('shortcode:video', shortcodeMedia.videoUrl || null);
    pushCandidate('shortcode:image', shortcodeMedia.imageUrl || null);
  }

  return candidates;
}

async function diagnoseMediaFetch(
  metadata: Metadata | null,
  mediaPayload: MediaPayload
): Promise<void> {
  const candidates = await collectDiagnosticCandidates(
    mediaPayload,
    metadata?.post_url || null,
    metadata?.post_id || null
  );
  if (!candidates.length) return;
  try {
    await sendMessage({
      type: 'media:diagnose',
      payload: {
        postUrl: metadata?.post_url || null,
        postId: metadata?.post_id || null,
        mediaType: mediaPayload.mediaType,
        selected: {
          mediaUrl: mediaPayload.mediaUrl,
          posterUrl: mediaPayload.posterUrl || null,
          fallbackMediaUrl: mediaPayload.fallbackMediaUrl || null,
        },
        candidates,
      },
    });
  } catch (error) {
    // Ignore diagnostics failures.
  }
}

function createOverlay(article: HTMLElement): void {
  const existingOverlay = article.querySelector(`.${OVERLAY_CLASS}`) as HTMLDivElement | null;
  const mediaEl = findPrimaryMedia(article);
  if (existingOverlay) {
    if (mediaEl) {
      const container = getOverlayContainer(mediaEl, article);
      if (container) {
        positionOverlay(existingOverlay, mediaEl, container);
      }
    }
    return;
  }
  const container = mediaEl ? getOverlayContainer(mediaEl, article) : article;
  if (!container) return;

  const overlay = document.createElement('div');
  overlay.className = OVERLAY_CLASS;
  const button = document.createElement('button');
  button.type = 'button';
  button.className = BUTTON_CLASS;
  button.textContent = 'Ingest';

  const status = document.createElement('span');
  status.className = STATUS_CLASS;
  status.textContent = 'LP';

  overlay.appendChild(status);
  overlay.appendChild(button);
  container.appendChild(overlay);
  if (mediaEl) {
    positionOverlay(overlay, mediaEl, container);
  }

  button.addEventListener('click', (event) => {
    event.preventDefault();
    event.stopPropagation();
    void handleIngest(article, button);
  });
}

function positionOverlay(
  overlay: HTMLDivElement,
  mediaEl: MediaElement,
  container: HTMLElement
): void {
  const margin = 12;
  requestAnimationFrame(() => {
    const mediaRect = mediaEl.getBoundingClientRect();
    const containerRect = container.getBoundingClientRect();
    if (!mediaRect.width || !mediaRect.height) return;
    const overlayRect = overlay.getBoundingClientRect();
    const offsetRight = mediaRect.right - containerRect.left;
    const offsetTop = mediaRect.top - containerRect.top;
    const left = Math.max(margin, offsetRight - overlayRect.width - margin);
    const top = Math.max(margin, offsetTop + margin);
    overlay.style.left = `${Math.round(left)}px`;
    overlay.style.top = `${Math.round(top)}px`;
    overlay.style.right = 'auto';
  });
}

function getPostContainers(): HTMLElement[] {
  const articles = Array.from(
    document.querySelectorAll('article, div[role="article"]')
  ) as HTMLElement[];
  if (articles.length > 0) return articles;
  const mains = Array.from(document.querySelectorAll('main')) as HTMLElement[];
  return mains;
}

function createOverlays(): void {
  const containers = getPostContainers();
  containers.forEach((article) => createOverlay(article));
}

function observeFeed(): void {
  createOverlays();
  const observer = new MutationObserver(() => {
    createOverlays();
  });
  observer.observe(document.body, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ['src', 'srcset', 'style', 'class'],
  });
  const refreshInterval = window.setInterval(() => {
    createOverlays();
  }, 1500);
  window.addEventListener(
    'beforeunload',
    () => {
      window.clearInterval(refreshInterval);
      observer.disconnect();
    },
    { once: true }
  );
}

async function ingestActivePost(): Promise<IngestResponse> {
  const article = document.querySelector('article') as HTMLElement | null;
  if (!article) {
    return { ok: false, error: 'No post found on this page.' };
  }
  return handleIngest(article, null);
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === 'ingest:active') {
    void ingestActivePost().then(sendResponse);
    return true;
  }
  return false;
});

observeFeed();
startPerformanceObserver();
