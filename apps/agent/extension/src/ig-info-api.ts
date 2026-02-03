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

function firstUrlFromList(
  items: unknown,
  urlKey: 'url'
): string | null {
  if (!Array.isArray(items)) return null;
  for (const item of items) {
    if (item && typeof item === 'object' && urlKey in item) {
      const url = (item as Record<string, unknown>)[urlKey];
      if (typeof url === 'string') return url;
    }
  }
  return null;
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
