import { createEffect, onCleanup } from 'solid-js';
import type { Accessor } from 'solid-js';

import { buildEventPath } from '@localpulse/api-contracts';
import type { EventDetail, PosterMedia } from '@localpulse/api-contracts';

// Mirror the SEO route in `services/backend/src/services/seo/metadata.ts`
// so the share-sheet preview rendered from `document.head` on client-side
// navigation matches what crawlers see on a hard load.

const DEFAULT_EVENT_DESCRIPTION = 'Discover events on Local Pulse.';
const MAX_DESCRIPTION_LENGTH = 180;

const META_SELECTORS = {
  ogTitle: 'meta[property="og:title"]',
  ogDescription: 'meta[property="og:description"]',
  ogUrl: 'meta[property="og:url"]',
  ogImage: 'meta[property="og:image"]',
  ogImageWidth: 'meta[property="og:image:width"]',
  ogImageHeight: 'meta[property="og:image:height"]',
  twitterTitle: 'meta[name="twitter:title"]',
  twitterDescription: 'meta[name="twitter:description"]',
  twitterImage: 'meta[name="twitter:image"]',
} as const;

type MetaKey = keyof typeof META_SELECTORS;

interface MetaCache {
  readonly elements: Map<MetaKey, HTMLMetaElement>;
  readonly baseline: Map<MetaKey, string>;
}

// Captured once on first hook construction so subsequent instances
// restore to the original baseline — not whatever a dead-instance
// stale effect left behind during route transitions. SolidJS Router
// can run a unit-disposed createEffect one more time after onCleanup
// fires; without this cache the next instance would snapshot the
// polluted content and treat it as the "baseline".
let cachedMeta: MetaCache | null = null;

function getMetaCache(): MetaCache {
  if (cachedMeta) return cachedMeta;
  const elements = new Map<MetaKey, HTMLMetaElement>();
  const baseline = new Map<MetaKey, string>();
  for (const key of Object.keys(META_SELECTORS) as MetaKey[]) {
    const el = document.head.querySelector<HTMLMetaElement>(
      META_SELECTORS[key],
    );
    if (!el) continue;
    elements.set(key, el);
    baseline.set(key, el.content);
  }
  cachedMeta = { elements, baseline };
  return cachedMeta;
}

export function resetMetaCacheForTesting(): void {
  cachedMeta = null;
}

export function trimShareDescription(value: string | null | undefined): string {
  const text = (value ?? '').trim();
  if (!text) return DEFAULT_EVENT_DESCRIPTION;
  if (text.length <= MAX_DESCRIPTION_LENGTH) return text;
  const truncated = text
    .slice(0, MAX_DESCRIPTION_LENGTH - 1)
    .replace(/\s+$/g, '');
  return `${truncated}…`;
}

export function pickPrimaryImage(detail: EventDetail): PosterMedia | null {
  let fallback: PosterMedia | null = null;
  for (const media of detail.poster_media) {
    if (media.media_type !== 'image') continue;
    if (media.is_primary) return media;
    if (fallback === null) fallback = media;
  }
  return fallback;
}

export function useEventShareMeta(
  detail: Accessor<EventDetail | null | undefined>,
): void {
  const { elements, baseline } = getMetaCache();

  const set = (key: MetaKey, value: string): void => {
    const element = elements.get(key);
    if (element) element.content = value;
  };

  const restore = (): void => {
    for (const [key, content] of baseline) set(key, content);
  };

  createEffect(() => {
    const value = detail();
    if (!value) return;

    const title = value.event.title.trim() || 'Event';
    const description = trimShareDescription(value.event.description);
    const imageUrl = (value.poster_url ?? '').trim() || null;
    const primaryImage = pickPrimaryImage(value);
    // Derive the canonical URL from the event detail (not
    // `window.location.href`) because SolidJS router updates the URL
    // and `createResource` settles independently — reading
    // `location.href` here lands one navigation behind.
    const path = buildEventPath({
      posterId: value.poster.poster_id,
      title: value.event.title,
      venueCity: value.venue_city,
    });
    const url = new URL(path, window.location.origin).toString();

    // Reset to baseline first so partial coverage (e.g. an event
    // without a poster image) doesn't leak the previous event's
    // image/dimension tags.
    restore();

    set('ogTitle', title);
    set('ogDescription', description);
    set('ogUrl', url);
    set('twitterTitle', title);
    set('twitterDescription', description);
    if (imageUrl) {
      set('ogImage', imageUrl);
      set('twitterImage', imageUrl);
      if (primaryImage?.width && primaryImage?.height) {
        set('ogImageWidth', String(Math.trunc(primaryImage.width)));
        set('ogImageHeight', String(Math.trunc(primaryImage.height)));
      }
    }
  });

  onCleanup(restore);
}
