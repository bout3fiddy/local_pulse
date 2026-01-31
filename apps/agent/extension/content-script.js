const OVERLAY_CLASS = 'lp-overlay-root';
const BUTTON_CLASS = 'lp-overlay-button';
const STATUS_CLASS = 'lp-overlay-status';
const MIN_IMAGE_SIZE = 200;
const MAX_SNAPSHOT_CHARS = 12000;
const MAX_SNAPSHOTS = 5;

let debugSettingPromise = null;

function getChromeApi() {
  return globalThis.chrome || null;
}

function getRuntimeApi() {
  const chromeApi = getChromeApi();
  if (chromeApi?.runtime?.sendMessage) {
    return chromeApi.runtime;
  }
  const browserApi = globalThis.browser;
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

function loadDebugSetting() {
  if (!debugSettingPromise) {
    debugSettingPromise = new Promise((resolve) => {
      const storage = getStorageArea();
      if (!storage) {
        resolve(false);
        return;
      }
      storage.get({ debugDomSnapshot: false }, (items) => {
        resolve(Boolean(items?.debugDomSnapshot));
      });
    });
  }
  return debugSettingPromise;
}

function sanitizeSnapshot(article) {
  const clone = article.cloneNode(true);
  const walker = document.createTreeWalker(clone, NodeFilter.SHOW_TEXT);
  const textNodes = [];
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

function storeDomSnapshot(snapshot) {
  return new Promise((resolve) => {
    const chromeApi = getChromeApi();
    if (!chromeApi?.storage?.local) {
      resolve();
      return;
    }
    chromeApi.storage.local.get({ domSnapshots: [] }, (items) => {
      const existing = Array.isArray(items?.domSnapshots) ? items.domSnapshots : [];
      const nextSnapshots = [snapshot, ...existing].slice(0, MAX_SNAPSHOTS);
      chromeApi.storage.local.set({ domSnapshots: nextSnapshots }, () => resolve());
    });
  });
}

async function recordDomSnapshot(article, metadata) {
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

function isVisible(element) {
  if (!element) return false;
  const rect = element.getBoundingClientRect();
  return rect.width >= MIN_IMAGE_SIZE && rect.height >= MIN_IMAGE_SIZE;
}

function findPrimaryImage(article) {
  const images = Array.from(article.querySelectorAll('img'));
  const candidates = images.filter((img) => {
    if (!img || !img.src) return false;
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

function getOverlayContainer(imageEl) {
  const container = imageEl.closest('div');
  if (!container) return null;
  const style = window.getComputedStyle(container);
  if (style.position === 'static') {
    container.style.position = 'relative';
  }
  return container;
}

function extractPostUrl(article) {
  const link = article.querySelector('a[href*="/p/"]') || article.querySelector('a[href*="/reel/"]');
  return link ? link.href : null;
}

function extractPostId(postUrl) {
  if (!postUrl) return null;
  try {
    const url = new URL(postUrl);
    const parts = url.pathname.split('/').filter(Boolean);
    return parts.length >= 2 ? parts[1] : null;
  } catch {
    return null;
  }
}

function extractAccount(article) {
  const header = article.querySelector('header');
  if (!header) return { handle: null, url: null };
  const link = Array.from(header.querySelectorAll('a')).find((anchor) => {
    if (!anchor.href) return false;
    const href = anchor.getAttribute('href') || '';
    return href.startsWith('/') && !href.includes('/p/') && !href.includes('/reel/');
  });
  if (!link) return { handle: null, url: null };
  const url = link.href;
  const handle = link.getAttribute('href')?.split('/').filter(Boolean)[0] || null;
  return { handle, url };
}

function expandCaption(article) {
  const moreButtons = Array.from(article.querySelectorAll('button, span'));
  const target = moreButtons.find((el) => {
    const text = el.textContent?.trim().toLowerCase();
    return text === 'more' || text === 'see more';
  });
  if (target) {
    target.click();
  }
}

function extractCaption(article) {
  const commentList = article.querySelector('ul');
  if (!commentList) return null;
  const firstItem = commentList.querySelector('li');
  if (!firstItem) return null;
  const captionSpan = firstItem.querySelector('span[dir="auto"]');
  const text = captionSpan?.textContent?.trim();
  return text || null;
}

function extractHashtags(text) {
  if (!text) return null;
  const tags = Array.from(text.matchAll(/#([\p{L}\p{N}_]+)/gu)).map((match) => match[1]);
  return tags.length ? Array.from(new Set(tags)) : null;
}

function extractMentions(text) {
  if (!text) return null;
  const tags = Array.from(text.matchAll(/@([\p{L}\p{N}._]+)/gu)).map((match) => match[1]);
  return tags.length ? Array.from(new Set(tags)) : null;
}

async function extractTaggedAccounts(article, accountHandle) {
  const tagButton = Array.from(article.querySelectorAll('button')).find((button) => {
    const label = button.getAttribute('aria-label') || '';
    return label.toLowerCase().includes('tag');
  });
  if (tagButton) {
    try {
      tagButton.click();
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

async function extractMetadata(article) {
  expandCaption(article);
  const postUrl = extractPostUrl(article);
  const postId = extractPostId(postUrl);
  const { handle, url } = extractAccount(article);
  const timeEl = article.querySelector('time');
  const timestampIso = timeEl?.getAttribute('datetime') || null;
  const locationLink = article.querySelector('a[href*="/locations/"]');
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

function fetchImagePayload(imageEl) {
  if (!imageEl) return null;
  const src = imageEl.currentSrc || imageEl.src;
  if (!src) return null;
  return {
    imageUrl: src,
    filename: 'poster.jpg',
  };
}

function sendMessage(message) {
  return new Promise((resolve) => {
    const runtime = getRuntimeApi();
    if (!runtime) {
      resolve({ ok: false, error: 'Extension runtime unavailable' });
      return;
    }
    runtime.sendMessage(message, (response) => {
      if (runtime.lastError) {
        resolve({ ok: false, error: runtime.lastError.message });
        return;
      }
      resolve(response);
    });
  });
}

function setButtonState(button, state, label) {
  if (state) {
    button.dataset.state = state;
  } else {
    delete button.dataset.state;
  }
  if (label) {
    button.textContent = label;
  }
}

async function handleIngest(article, button) {
  setButtonState(button, 'loading', 'Ingesting…');
  button.disabled = true;
  const imageEl = findPrimaryImage(article);
  const imagePayload = await fetchImagePayload(imageEl);
  if (!imagePayload) {
    setButtonState(button, 'error', 'No image');
    button.disabled = false;
    return;
  }
  const metadata = await extractMetadata(article);
  await recordDomSnapshot(article, metadata);
  if (metadata?.post_id) {
    imagePayload.filename = `poster-${metadata.post_id}.jpg`;
  }

  const response = await sendMessage({
    type: 'ingest',
    payload: {
      ...imagePayload,
      metadata,
    },
  });

  if (!response || !response.ok) {
    const errorLabel = response?.error
      ? response.error.slice(0, 24)
      : 'Failed';
    setButtonState(button, 'error', errorLabel);
    button.disabled = false;
    return;
  }

  if (response.manualOpened) {
    setButtonState(button, 'success', 'Opened');
    button.disabled = false;
    return;
  }

  if (response.run?.idempotencyHit) {
    setButtonState(button, 'duplicate', 'Already ingested');
    button.disabled = false;
    return;
  }

  setButtonState(button, 'queued', 'Queued');
  button.disabled = false;
}

function createOverlay(article) {
  const imageEl = findPrimaryImage(article);
  if (!imageEl) return;
  const container = getOverlayContainer(imageEl);
  if (!container) return;
  if (container.querySelector(`.${OVERLAY_CLASS}`)) return;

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

function scanArticles() {
  const articles = document.querySelectorAll('article');
  articles.forEach((article) => createOverlay(article));
}

const observer = new MutationObserver(() => {
  window.requestAnimationFrame(scanArticles);
});

observer.observe(document.body, { childList: true, subtree: true });
scanArticles();
