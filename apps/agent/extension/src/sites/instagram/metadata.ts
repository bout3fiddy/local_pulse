import { normalizePostUrl } from './media-selection';

export type InstagramMetadata = {
  post_url: string | null;
  post_id: string | null;
  account_handle: string | null;
  account_url: string | null;
  timestamp_iso: string | null;
  location_name: string | null;
  location_url: string | null;
  caption_text: string | null;
  caption_urls: string[] | null;
  hashtags: string[] | null;
  mentions: string[] | null;
  tagged_accounts: string[] | null;
};

export type CaptionData = Pick<
  InstagramMetadata,
  'caption_urls' | 'hashtags' | 'mentions'
>;

const URL_REGEX = /\b((?:https?:\/\/|www\.)[^\s<>"'()]+[^\s<>"'().,!?;:])\b/gi;

function extractPostUrl(article: HTMLElement): string | null {
  const links = Array.from(
    article.querySelectorAll('a[href*="/p/"], a[href*="/reel/"]')
  ) as HTMLAnchorElement[];
  for (const link of links) {
    const normalized = normalizePostUrl(link.href);
    if (normalized) return normalized;
  }
  // Fallback: some Instagram layouts don't include a /p/ link inside the <article>.
  // When we're on a post permalink page, window.location is the best source of truth.
  try {
    const href = typeof window !== 'undefined' ? window.location?.href : null;
    const normalized = normalizePostUrl(href);
    if (normalized) return normalized;
  } catch {
    // Ignore location access failures.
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

function normalizeCaptionUrl(raw: string): string | null {
  const trimmed = raw.trim().replace(/[),.!?;:]+$/, '');
  if (!trimmed) return null;
  const withScheme = trimmed.startsWith('www.') ? `https://${trimmed}` : trimmed;
  try {
    const parsed = new URL(withScheme);
    return parsed.href;
  } catch {
    return null;
  }
}

function extractCaptionUrls(text: string | null): string[] | null {
  if (!text) return null;
  const matches = Array.from(text.matchAll(URL_REGEX)).map((match) => match[1]);
  if (!matches.length) return null;
  const unique: string[] = [];
  const seen = new Set<string>();
  for (const raw of matches) {
    const normalized = normalizeCaptionUrl(raw);
    if (!normalized) continue;
    const key = normalized.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    unique.push(normalized);
  }
  return unique.length ? unique : null;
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

export function extractCaptionData(text: string | null): CaptionData {
  return {
    caption_urls: extractCaptionUrls(text),
    hashtags: extractHashtags(text),
    mentions: extractMentions(text),
  };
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

export async function extractInstagramMetadata(article: HTMLElement): Promise<InstagramMetadata> {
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
  const { caption_urls: captionUrls, hashtags, mentions } = extractCaptionData(captionText);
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
    caption_urls: captionUrls,
    hashtags,
    mentions,
    tagged_accounts: taggedAccounts,
  };
}
