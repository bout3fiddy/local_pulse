export function extractAppIdFromScripts(scripts: string[]): string | null {
  const pattern = /"X-IG-App-ID":"(\d+)"/;
  for (const script of scripts) {
    if (!script) continue;
    const match = script.match(pattern);
    if (match?.[1]) return match[1];
  }
  return null;
}

export function extractMediaIdFromHtml(html: string): string | null {
  const patterns = [
    /instagram:\/\/media\?id=(\d+)/,
    /"media_id":"(\d+)"/,
    /"media_id":(\d+)/,
  ];
  for (const pattern of patterns) {
    const match = html.match(pattern);
    if (match?.[1]) return match[1];
  }
  return null;
}

export type InfoApiMetadata = {
  captionText?: string | null;
  taggedAccounts?: string[] | null;
  locationName?: string | null;
};

function extractCaptionText(root: Record<string, unknown>): string | null {
  const caption = root['caption'];
  if (!caption || typeof caption !== 'object') return null;
  const text = (caption as Record<string, unknown>)['text'];
  return typeof text === 'string' && text.trim() ? text.trim() : null;
}

function extractTaggedAccounts(root: Record<string, unknown>): string[] | null {
  const usertags = root['usertags'];
  if (!usertags || typeof usertags !== 'object') return null;
  const tags = (usertags as Record<string, unknown>)['in'];
  if (!Array.isArray(tags)) return null;
  const usernames = tags
    .map((tag) => {
      if (!tag || typeof tag !== 'object') return null;
      const user = (tag as Record<string, unknown>)['user'];
      if (user && typeof user === 'object') {
        const username = (user as Record<string, unknown>)['username'];
        return typeof username === 'string' ? username : null;
      }
      return null;
    })
    .filter((username): username is string => Boolean(username));
  return usernames.length ? Array.from(new Set(usernames)) : null;
}

function extractLocationName(root: Record<string, unknown>): string | null {
  const location = root['location'];
  if (!location || typeof location !== 'object') return null;
  const name = (location as Record<string, unknown>)['name'];
  return typeof name === 'string' && name.trim() ? name.trim() : null;
}

export function extractInfoApiMetadata(payload: unknown): InfoApiMetadata {
  if (!payload || typeof payload !== 'object') return {};
  const record = payload as Record<string, unknown>;
  const items = record['items'];
  if (!Array.isArray(items) || items.length === 0) return {};
  const root = items[0];
  if (!root || typeof root !== 'object') return {};
  const rootRecord = root as Record<string, unknown>;
  return {
    captionText: extractCaptionText(rootRecord),
    taggedAccounts: extractTaggedAccounts(rootRecord),
    locationName: extractLocationName(rootRecord),
  };
}

function firstUrlFromList(
  items: unknown,
  urlKey: 'url'
): string | null {
  if (!Array.isArray(items)) return null;
  let best: { url: string; score: number } | null = null;
  let firstUrl: string | null = null;

  for (const item of items) {
    if (!item || typeof item !== 'object' || !(urlKey in item)) continue;
    const record = item as Record<string, unknown>;
    const url = record[urlKey];
    if (typeof url !== 'string') continue;
    if (!firstUrl) firstUrl = url;

    // Prefer the largest candidate when width/height are available.
    const width = typeof record['width'] === 'number' ? record['width'] : null;
    const height = typeof record['height'] === 'number' ? record['height'] : null;
    const score = width && height ? width * height : 0;
    if (!best || score > best.score) {
      best = { url, score };
    }
  }

  return best?.url || firstUrl;
}

export function extractInfoApiMedia(
  payload: unknown,
  imgIndex: number | null
): { videoUrl?: string; imageUrl?: string } {
  if (!payload || typeof payload !== 'object') return {};
  const record = payload as Record<string, unknown>;
  const items = record['items'];
  if (!Array.isArray(items) || items.length === 0) return {};
  const root = items[0];
  if (!root || typeof root !== 'object') return {};
  let node = root as Record<string, unknown>;
  const carousel = node['carousel_media'];
  if (Array.isArray(carousel) && carousel.length > 0) {
    const index = imgIndex ?? 0;
    node = (carousel[Math.max(0, Math.min(index, carousel.length - 1))] ||
      carousel[0]) as Record<string, unknown>;
  }

  const videoUrl = firstUrlFromList(node['video_versions'], 'url') || undefined;
  const imageVersions = node['image_versions2'] as Record<string, unknown> | undefined;
  const imageUrl = firstUrlFromList(imageVersions?.['candidates'], 'url') || undefined;

  return { videoUrl, imageUrl };
}
