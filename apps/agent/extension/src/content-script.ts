type IngestResponse = {
  ok?: boolean;
  error?: string;
  run?: { idempotencyHit?: boolean };
  manualOpened?: boolean;
};

type ImagePayload = {
  imageUrl: string;
  filename: string;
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

let debugSettingPromise: Promise<boolean> | null = null;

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

function loadDebugSetting(): Promise<boolean> {
  if (!debugSettingPromise) {
    debugSettingPromise = new Promise((resolve) => {
      const storage = getStorageArea();
      if (!storage) {
        resolve(false);
        return;
      }
      storage.get({ debugDomSnapshot: false }, (items) => {
        resolve(Boolean((items as { debugDomSnapshot?: boolean })?.debugDomSnapshot));
      });
    });
  }
  return debugSettingPromise;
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
  const enabled = await loadDebugSetting();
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
  const image = findPrimaryImage(article);
  if (image) return image;
  const videos = Array.from(article.querySelectorAll('video'));
  const candidate = videos.find((video) => {
    if (!video) return false;
    if (!video.poster && !video.currentSrc && !video.src) return false;
    return isVisible(video);
  });
  return candidate || null;
}

function getOverlayContainer(element: MediaElement, article: HTMLElement): HTMLElement | null {
  const container = (element.closest('div') || article) as HTMLElement | null;
  if (!container) return null;
  const style = window.getComputedStyle(container);
  if (style.position === 'static') {
    container.style.position = 'relative';
  }
  return container;
}

function extractPostUrl(article: HTMLElement): string | null {
  const link =
    article.querySelector('a[href*="/p/"]') || article.querySelector('a[href*="/reel/"]');
  return link ? (link as HTMLAnchorElement).href : null;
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

function fetchImagePayload(mediaEl: MediaElement | null): ImagePayload | null {
  if (!mediaEl) return null;
  const src =
    mediaEl instanceof HTMLVideoElement
      ? mediaEl.poster || mediaEl.currentSrc || mediaEl.src
      : resolveImageSource(mediaEl);
  if (!src) return null;
  return {
    imageUrl: src,
    filename: 'poster.jpg',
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
    const mediaEl = findPrimaryMedia(article);
    const imagePayload = fetchImagePayload(mediaEl);
    if (!imagePayload) {
      setButtonState(button || null, 'error', 'No image');
      if (button) {
        button.disabled = false;
      }
      return { ok: false, error: 'No image found' };
    }
    const metadata = await extractMetadata(article);
    await recordDomSnapshot(article, metadata);
    if (metadata?.post_id) {
      imagePayload.filename = `poster-${metadata.post_id}.jpg`;
    }

    const response = await sendMessage<IngestResponse>({
      type: 'ingest',
      payload: {
        ...imagePayload,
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

function createOverlay(article: HTMLElement): void {
  if (article.querySelector(`.${OVERLAY_CLASS}`)) return;
  const mediaEl = findPrimaryMedia(article);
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

  button.addEventListener('click', (event) => {
    event.preventDefault();
    event.stopPropagation();
    void handleIngest(article, button);
  });
}

function createOverlays(): void {
  const articles = Array.from(
    document.querySelectorAll('article, div[role="article"]')
  ) as HTMLElement[];
  articles.forEach((article) => createOverlay(article));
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
