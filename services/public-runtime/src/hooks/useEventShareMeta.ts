import { createEffect, onCleanup } from 'solid-js';
import type { Accessor } from 'solid-js';

import { buildEventPath } from '@localpulse/api-contracts';
import type { EventDetail } from '@localpulse/api-contracts';

// Mirror the SEO route in `services/backend/src/services/seo/metadata.ts`
// so the share-sheet preview rendered from `document.head` on client-side
// navigation matches what crawlers see on a hard load.

const DEFAULT_EVENT_DESCRIPTION = 'Discover events on Local Pulse.';
const MAX_DESCRIPTION_LENGTH = 180;

const META_SELECTORS = {
  description: 'meta[name="description"]',
  ogType: 'meta[property="og:type"]',
  ogTitle: 'meta[property="og:title"]',
  ogDescription: 'meta[property="og:description"]',
  ogUrl: 'meta[property="og:url"]',
  ogImage: 'meta[property="og:image"]',
  ogImageWidth: 'meta[property="og:image:width"]',
  ogImageHeight: 'meta[property="og:image:height"]',
  twitterCard: 'meta[name="twitter:card"]',
  twitterTitle: 'meta[name="twitter:title"]',
  twitterDescription: 'meta[name="twitter:description"]',
  twitterImage: 'meta[name="twitter:image"]',
} as const;

type MetaKey = keyof typeof META_SELECTORS;

// Mirror of `services/public-runtime/index.html`'s baseline OG/Twitter
// tags. Hardcoded rather than snapshotted from `document.head` because
// on a hard-loaded event page the SEO route (`renderEventPageHtml`)
// strips the baseline and injects the event head, so there is no
// baseline to read at module load. Keep in sync with `index.html`.
export const HOME_BASELINE_META: Readonly<Record<MetaKey, string>> = {
  description: 'Local Pulse - Discover events in your city',
  ogType: 'website',
  ogTitle: 'Local Pulse: Discover Local Events',
  ogDescription: 'Find events, concerts, and cultural happenings near you',
  ogUrl: 'https://localpulse.nl/',
  ogImage: 'https://localpulse.nl/static/og-home.png',
  ogImageWidth: '1200',
  ogImageHeight: '630',
  twitterCard: 'summary_large_image',
  twitterTitle: 'Local Pulse: Discover Local Events',
  twitterDescription: 'Find events, concerts, and cultural happenings near you',
  twitterImage: 'https://localpulse.nl/static/og-home.png',
};

// Element refs are cached lazily so subsequent hook instances skip
// the `querySelector` work and so the new instance never snapshots
// content polluted by a disposed-instance stale effect run that
// SolidJS Router can fire once more after `onCleanup`.
let cachedElements: Map<MetaKey, HTMLMetaElement> | null = null;
let cachedCanonical: HTMLLinkElement | null = null;

function getMetaElements(): Map<MetaKey, HTMLMetaElement> {
  if (cachedElements) return cachedElements;
  const elements = new Map<MetaKey, HTMLMetaElement>();
  for (const key of Object.keys(META_SELECTORS) as MetaKey[]) {
    const el = document.head.querySelector<HTMLMetaElement>(
      META_SELECTORS[key],
    );
    if (el) elements.set(key, el);
  }
  cachedElements = elements;
  return cachedElements;
}

function setCanonicalHref(href: string): void {
  if (!cachedCanonical || !cachedCanonical.isConnected) {
    cachedCanonical = document.head.querySelector<HTMLLinkElement>(
      'link[rel="canonical"]',
    );
  }
  if (!cachedCanonical) {
    cachedCanonical = document.createElement('link');
    cachedCanonical.rel = 'canonical';
    document.head.appendChild(cachedCanonical);
  }
  cachedCanonical.href = href;
}

export function resetMetaCacheForTesting(): void {
  cachedElements = null;
  cachedCanonical = null;
}

function absolutizeUrl(raw: string): string {
  if (/^https?:\/\//i.test(raw)) return raw;
  return new URL(raw, window.location.origin).toString();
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

// Mirror `resolveImageDimensions` in
// `services/backend/src/services/seo/metadata.ts`: prefer the primary
// image's dimensions, fall back to any image-type media row that
// carries width and height. This decouples dimension lookup from URL
// lookup (the URL is `detail.poster_url`, canonical for the event).
export function pickImageDimensions(
  detail: EventDetail,
): { width: number; height: number } | null {
  // First pass mirrors the backend exactly — no `media_type` filter
  // on the primary row, so a primary video with known dimensions
  // still emits dimensions (the URL still comes from poster_url).
  for (const m of detail.poster_media) {
    if (m.is_primary && m.width && m.height) {
      return { width: m.width, height: m.height };
    }
  }
  for (const m of detail.poster_media) {
    if (m.media_type === 'image' && m.width && m.height) {
      return { width: m.width, height: m.height };
    }
  }
  return null;
}

export function useEventShareMeta(
  detail: Accessor<EventDetail | null | undefined>,
): void {
  const elements = getMetaElements();

  const set = (key: MetaKey, value: string): void => {
    const element = elements.get(key);
    if (element) element.content = value;
  };

  const restore = (): void => {
    for (const key of Object.keys(HOME_BASELINE_META) as MetaKey[]) {
      set(key, HOME_BASELINE_META[key]);
    }
    setCanonicalHref(HOME_BASELINE_META.ogUrl);
  };

  createEffect(() => {
    const value = detail();
    // `undefined` is the loading / pre-fetch state. On a hard-loaded
    // event page the SEO route already injected the correct head, so
    // we must NOT clobber it with the home baseline while we wait.
    if (value === undefined) return;
    // Empty-state restore: when `detail()` flips to null (404,
    // deleted event, fetch error) the component stays mounted, so
    // `onCleanup` does not run. Without this, the previous event's
    // tags would linger on the empty/error UI.
    if (value === null) {
      restore();
      return;
    }

    const title = value.event.title.trim() || 'Event';
    const description = trimShareDescription(value.event.description);
    const rawImage = (value.poster_url ?? '').trim();
    const imageUrl = rawImage ? absolutizeUrl(rawImage) : null;
    const dimensions = pickImageDimensions(value);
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

    // og:type mirrors the SEO route, which emits `event` for event
    // pages. Without this, an SPA-navigated event would still claim
    // `og:type=website` from the home baseline.
    set('ogType', 'event');
    // The standard `<meta name="description">` is what crawlers and
    // SEO tools fall back to when OG description is absent — the
    // backend SEO route updates it on hard-load, so the SPA must too.
    set('description', description);
    set('ogTitle', title);
    set('ogDescription', description);
    set('ogUrl', url);
    setCanonicalHref(url);
    set('twitterTitle', title);
    set('twitterDescription', description);
    if (imageUrl) {
      // Twitter renders a large image card when present, summary
      // (text-only) otherwise — match the backend SEO route.
      set('twitterCard', 'summary_large_image');
      set('ogImage', imageUrl);
      set('twitterImage', imageUrl);
      if (dimensions) {
        set('ogImageWidth', String(Math.trunc(dimensions.width)));
        set('ogImageHeight', String(Math.trunc(dimensions.height)));
      } else {
        // Event has an image but its `poster_media` row carries no
        // dimensions. Clear the home baseline 1200×630 so consumers
        // don't render the event poster with home-image dimensions.
        set('ogImageWidth', '');
        set('ogImageHeight', '');
      }
    } else {
      // No event image — backend SEO route omits image tags entirely
      // and falls back to `twitter:card=summary`. Mirror that by
      // clearing the home baseline so the preview doesn't advertise
      // the Local Pulse logo as if it were the event poster.
      set('twitterCard', 'summary');
      set('ogImage', '');
      set('twitterImage', '');
      set('ogImageWidth', '');
      set('ogImageHeight', '');
    }
  });

  onCleanup(restore);
}
