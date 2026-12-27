import { readFileSync } from 'node:fs';
import { resolve as resolvePath } from 'node:path';

import { createRoot, createSignal } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import type { EventDetail, PosterMedia } from '@localpulse/api-contracts';

import {
  HOME_BASELINE_META,
  pickImageDimensions,
  resetMetaCacheForTesting,
  trimShareDescription,
  useEventShareMeta,
} from './useEventShareMeta';

const BASELINE_TITLE = 'Local Pulse: Discover Local Events';
const BASELINE_DESCRIPTION =
  'Find events, concerts, and cultural happenings near you';
const BASELINE_URL = 'https://localpulse.nl/';
const BASELINE_IMAGE = 'https://localpulse.nl/static/og-home.png';
const BASELINE_WIDTH = '1200';
const BASELINE_HEIGHT = '630';
const BASELINE_TYPE = 'website';
const BASELINE_CARD = 'summary_large_image';
const BASELINE_NAME_DESCRIPTION = 'Local Pulse - Discover events in your city';

interface BaselineMeta {
  description: HTMLMetaElement;
  ogType: HTMLMetaElement;
  ogTitle: HTMLMetaElement;
  ogDescription: HTMLMetaElement;
  ogUrl: HTMLMetaElement;
  ogImage: HTMLMetaElement;
  ogImageWidth: HTMLMetaElement;
  ogImageHeight: HTMLMetaElement;
  twitterCard: HTMLMetaElement;
  twitterTitle: HTMLMetaElement;
  twitterDescription: HTMLMetaElement;
  twitterImage: HTMLMetaElement;
}

function makeMeta(
  attr: 'property' | 'name',
  key: string,
  content: string,
): HTMLMetaElement {
  const el = document.createElement('meta');
  el.setAttribute(attr, key);
  el.setAttribute('content', content);
  document.head.appendChild(el);
  return el;
}

function installBaseline(): BaselineMeta {
  return {
    description: makeMeta('name', 'description', BASELINE_NAME_DESCRIPTION),
    ogType: makeMeta('property', 'og:type', BASELINE_TYPE),
    ogTitle: makeMeta('property', 'og:title', BASELINE_TITLE),
    ogDescription: makeMeta('property', 'og:description', BASELINE_DESCRIPTION),
    ogUrl: makeMeta('property', 'og:url', BASELINE_URL),
    ogImage: makeMeta('property', 'og:image', BASELINE_IMAGE),
    ogImageWidth: makeMeta('property', 'og:image:width', BASELINE_WIDTH),
    ogImageHeight: makeMeta('property', 'og:image:height', BASELINE_HEIGHT),
    twitterCard: makeMeta('name', 'twitter:card', BASELINE_CARD),
    twitterTitle: makeMeta('name', 'twitter:title', BASELINE_TITLE),
    twitterDescription: makeMeta(
      'name',
      'twitter:description',
      BASELINE_DESCRIPTION,
    ),
    twitterImage: makeMeta('name', 'twitter:image', BASELINE_IMAGE),
  };
}

function clearMeta(): void {
  const selectors = [
    'meta[property^="og:"]',
    'meta[name^="twitter:"]',
    'meta[name="description"]',
    'link[rel="canonical"]',
  ];
  for (const selector of selectors) {
    for (const el of document.head.querySelectorAll(selector)) el.remove();
  }
}

function makePosterMedia(overrides: Partial<PosterMedia> = {}): PosterMedia {
  return {
    id: 'media-1',
    poster_id: 'poster-1',
    media_type: 'image',
    storage_path: null,
    preview_path: null,
    sort_order: 0,
    is_primary: true,
    width: 1080,
    height: 1350,
    duration_seconds: null,
    media_url: 'https://cdn.example/poster-1.jpg',
    preview_url: null,
    ...overrides,
  };
}

function makeEventDetail(overrides: Partial<EventDetail> = {}): EventDetail {
  return {
    poster: {
      poster_id: 'poster-1',
      status: 'published',
    },
    event: {
      poster_id: 'poster-1',
      title: 'Jazz Night at Tivoli',
      description: 'An evening of live jazz featuring local artists.',
      event_datetime: '2026-06-12T20:00:00Z',
      event_datetimes: [],
      performers: [],
      pricing: null,
      is_sold_out: false,
      is_cancelled: false,
      is_postponed: false,
      event_page_url: null,
    } as unknown as EventDetail['event'],
    poster_url: 'https://cdn.example/poster-1.jpg',
    poster_media: [makePosterMedia()],
    entities: [],
    venue_name: 'Tivoli',
    venue_city: 'Utrecht',
    venue_maps_url: null,
    ...overrides,
  };
}

describe('HOME_BASELINE_META', () => {
  // Drift guard: if someone edits `index.html` without updating
  // `HOME_BASELINE_META`, the share-meta restore would write the
  // old baseline back instead of the new one.
  it('matches the OG / Twitter tags in index.html', () => {
    // vitest runs with cwd at services/public-runtime
    const indexHtmlPath = resolvePath(process.cwd(), 'index.html');
    const html = readFileSync(indexHtmlPath, 'utf-8');
    const pick = (regex: RegExp): string => {
      const match = html.match(regex);
      if (!match) throw new Error(`missing tag: ${regex}`);
      return match[1] ?? '';
    };
    expect(pick(/<meta name="description" content="([^"]+)"/)).toBe(
      HOME_BASELINE_META.description,
    );
    expect(pick(/<meta property="og:type" content="([^"]+)"/)).toBe(
      HOME_BASELINE_META.ogType,
    );
    expect(pick(/<meta property="og:title" content="([^"]+)"/)).toBe(
      HOME_BASELINE_META.ogTitle,
    );
    expect(pick(/<meta property="og:description" content="([^"]+)"/)).toBe(
      HOME_BASELINE_META.ogDescription,
    );
    expect(pick(/<meta property="og:url" content="([^"]+)"/)).toBe(
      HOME_BASELINE_META.ogUrl,
    );
    expect(pick(/<meta property="og:image" content="([^"]+)"/)).toBe(
      HOME_BASELINE_META.ogImage,
    );
    expect(pick(/<meta property="og:image:width" content="([^"]+)"/)).toBe(
      HOME_BASELINE_META.ogImageWidth,
    );
    expect(pick(/<meta property="og:image:height" content="([^"]+)"/)).toBe(
      HOME_BASELINE_META.ogImageHeight,
    );
    expect(pick(/<meta name="twitter:card" content="([^"]+)"/)).toBe(
      HOME_BASELINE_META.twitterCard,
    );
    expect(pick(/<meta name="twitter:title" content="([^"]+)"/)).toBe(
      HOME_BASELINE_META.twitterTitle,
    );
    expect(pick(/<meta name="twitter:description" content="([^"]+)"/)).toBe(
      HOME_BASELINE_META.twitterDescription,
    );
    expect(pick(/<meta name="twitter:image" content="([^"]+)"/)).toBe(
      HOME_BASELINE_META.twitterImage,
    );
  });
});

describe('trimShareDescription', () => {
  it('falls back to the default copy when empty', () => {
    expect(trimShareDescription(null)).toBe('Discover events on Local Pulse.');
    expect(trimShareDescription('')).toBe('Discover events on Local Pulse.');
    expect(trimShareDescription('   ')).toBe(
      'Discover events on Local Pulse.',
    );
  });

  it('truncates long descriptions with an ellipsis', () => {
    const long = 'a'.repeat(300);
    const result = trimShareDescription(long);
    expect(result.endsWith('…')).toBe(true);
    expect(result.length).toBeLessThanOrEqual(180);
  });

  it('preserves short descriptions verbatim', () => {
    expect(trimShareDescription('  An evening of live jazz.  ')).toBe(
      'An evening of live jazz.',
    );
  });
});

describe('pickImageDimensions', () => {
  it('returns the primary image dimensions when present', () => {
    const primary = makePosterMedia({
      id: 'a',
      is_primary: true,
      width: 800,
      height: 600,
    });
    const secondary = makePosterMedia({
      id: 'b',
      is_primary: false,
      width: 1200,
      height: 900,
    });
    const detail = makeEventDetail({ poster_media: [secondary, primary] });
    expect(pickImageDimensions(detail)).toEqual({ width: 800, height: 600 });
  });

  // Regression: matches backend `resolveImageDimensions` — when the
  // primary image has no dimensions but a non-primary does, the
  // backend emits the non-primary's dimensions. The frontend must
  // do the same to keep the SPA share preview consistent.
  it('falls back to a non-primary image with dimensions when the primary has none', () => {
    const primary = makePosterMedia({
      id: 'a',
      is_primary: true,
      width: null,
      height: null,
    });
    const secondary = makePosterMedia({
      id: 'b',
      is_primary: false,
      width: 1200,
      height: 900,
    });
    const detail = makeEventDetail({ poster_media: [primary, secondary] });
    expect(pickImageDimensions(detail)).toEqual({ width: 1200, height: 900 });
  });

  // The first pass mirrors backend behavior exactly — no media_type
  // filter on the primary row. A primary video with dimensions
  // still emits its dimensions (the image URL is `poster_url`, not
  // tied to which media-row provides dimensions).
  it('returns the primary row dimensions even when its media_type is video', () => {
    const video = makePosterMedia({
      id: 'video',
      media_type: 'video',
      is_primary: true,
      width: 1920,
      height: 1080,
    });
    const image = makePosterMedia({
      id: 'img',
      is_primary: false,
      width: 800,
      height: 600,
    });
    const detail = makeEventDetail({ poster_media: [video, image] });
    expect(pickImageDimensions(detail)).toEqual({ width: 1920, height: 1080 });
  });

  it('falls back to image rows when the primary has no dimensions', () => {
    const video = makePosterMedia({
      id: 'video',
      media_type: 'video',
      is_primary: true,
      width: null,
      height: null,
    });
    const image = makePosterMedia({
      id: 'img',
      is_primary: false,
      width: 800,
      height: 600,
    });
    const detail = makeEventDetail({ poster_media: [video, image] });
    expect(pickImageDimensions(detail)).toEqual({ width: 800, height: 600 });
  });

  it('returns null when no images have dimensions', () => {
    const detail = makeEventDetail({
      poster_media: [makePosterMedia({ width: null, height: null })],
    });
    expect(pickImageDimensions(detail)).toBeNull();
  });

  it('returns null when there are no images', () => {
    const detail = makeEventDetail({ poster_media: [] });
    expect(pickImageDimensions(detail)).toBeNull();
  });
});

describe('useEventShareMeta', () => {
  let baseline: BaselineMeta;
  const originalLocation = window.location;

  beforeEach(() => {
    clearMeta();
    baseline = installBaseline();
    resetMetaCacheForTesting();
    Object.defineProperty(window, 'location', {
      configurable: true,
      value: new URL('https://localpulse.nl/events/utrecht/e/jazz--poster-1'),
      writable: true,
    });
  });

  afterEach(() => {
    clearMeta();
    Object.defineProperty(window, 'location', {
      configurable: true,
      value: originalLocation,
      writable: true,
    });
  });

  // Regression: client-side navigation to an event must overwrite the
  // baseline OG/Twitter tags so `navigator.share` previews the poster
  // instead of the home logo at `/static/og-home.png`.
  it('overrides baseline OG and Twitter tags with the event poster', async () => {
    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const [detail, setDetail] = createSignal<EventDetail | undefined>(
          undefined,
        );
        useEventShareMeta(detail);

        setDetail(makeEventDetail());

        queueMicrotask(() => {
          expect(baseline.ogImage.content).toBe(
            'https://cdn.example/poster-1.jpg',
          );
          expect(baseline.twitterImage.content).toBe(
            'https://cdn.example/poster-1.jpg',
          );
          expect(baseline.ogTitle.content).toBe('Jazz Night at Tivoli');
          expect(baseline.twitterTitle.content).toBe('Jazz Night at Tivoli');
          expect(baseline.ogDescription.content).toBe(
            'An evening of live jazz featuring local artists.',
          );
          expect(baseline.twitterDescription.content).toBe(
            'An evening of live jazz featuring local artists.',
          );
          expect(baseline.ogUrl.content).toBe(
            'https://localpulse.nl/events/utrecht/e/jazz-night-at-tivoli--poster-1/',
          );
          expect(baseline.ogImageWidth.content).toBe('1080');
          expect(baseline.ogImageHeight.content).toBe('1350');
          expect(baseline.ogType.content).toBe('event');
          expect(baseline.twitterCard.content).toBe('summary_large_image');
          expect(baseline.description.content).toBe(
            'An evening of live jazz featuring local artists.',
          );
          dispose();
          resolve();
        });
      });
    });
  });

  it('updates when detail switches to a new event', async () => {
    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const [detail, setDetail] = createSignal<EventDetail | undefined>(
          makeEventDetail(),
        );
        useEventShareMeta(detail);

        queueMicrotask(() => {
          expect(baseline.ogTitle.content).toBe('Jazz Night at Tivoli');

          setDetail(
            makeEventDetail({
              event: {
                ...makeEventDetail().event,
                title: 'Techno Night',
                description: 'Underground beats all night.',
              },
              poster_url: 'https://cdn.example/poster-2.jpg',
              poster_media: [
                makePosterMedia({
                  id: 'media-2',
                  poster_id: 'poster-2',
                  media_url: 'https://cdn.example/poster-2.jpg',
                  width: 800,
                  height: 1000,
                }),
              ],
            }),
          );

          queueMicrotask(() => {
            expect(baseline.ogTitle.content).toBe('Techno Night');
            expect(baseline.ogImage.content).toBe(
              'https://cdn.example/poster-2.jpg',
            );
            expect(baseline.ogImageWidth.content).toBe('800');
            expect(baseline.ogImageHeight.content).toBe('1000');
            dispose();
            resolve();
          });
        });
      });
    });
  });

  it('restores the baseline tags on cleanup', async () => {
    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const [detail] = createSignal<EventDetail | undefined>(
          makeEventDetail(),
        );
        useEventShareMeta(detail);

        queueMicrotask(() => {
          expect(baseline.ogImage.content).toBe(
            'https://cdn.example/poster-1.jpg',
          );
          dispose();

          queueMicrotask(() => {
            expect(baseline.ogImage.content).toBe(BASELINE_IMAGE);
            expect(baseline.ogTitle.content).toBe(BASELINE_TITLE);
            expect(baseline.ogDescription.content).toBe(BASELINE_DESCRIPTION);
            expect(baseline.ogUrl.content).toBe(BASELINE_URL);
            expect(baseline.twitterImage.content).toBe(BASELINE_IMAGE);
            expect(baseline.ogImageWidth.content).toBe(BASELINE_WIDTH);
            expect(baseline.ogImageHeight.content).toBe(BASELINE_HEIGHT);
            expect(baseline.ogType.content).toBe(BASELINE_TYPE);
            expect(baseline.twitterCard.content).toBe(BASELINE_CARD);
            expect(baseline.description.content).toBe(
              BASELINE_NAME_DESCRIPTION,
            );
            resolve();
          });
        });
      });
    });
  });

  it('leaves baseline tags alone while detail is undefined', async () => {
    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const [detail] = createSignal<EventDetail | undefined>(undefined);
        useEventShareMeta(detail);

        queueMicrotask(() => {
          expect(baseline.ogImage.content).toBe(BASELINE_IMAGE);
          expect(baseline.ogTitle.content).toBe(BASELINE_TITLE);
          dispose();
          resolve();
        });
      });
    });
  });

  // Regression: navigating to a deleted/404 event leaves `detail()`
  // null while EventPage stays mounted — the previous event's tags
  // must NOT linger on the empty/error state.
  it('restores baseline when detail flips from a value to null', async () => {
    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const [detail, setDetail] = createSignal<
          EventDetail | null | undefined
        >(makeEventDetail());
        useEventShareMeta(detail);

        queueMicrotask(() => {
          expect(baseline.ogImage.content).toBe(
            'https://cdn.example/poster-1.jpg',
          );

          setDetail(null);

          queueMicrotask(() => {
            expect(baseline.ogImage.content).toBe(BASELINE_IMAGE);
            expect(baseline.ogTitle.content).toBe(BASELINE_TITLE);
            expect(baseline.ogDescription.content).toBe(BASELINE_DESCRIPTION);
            expect(baseline.ogUrl.content).toBe(BASELINE_URL);
            dispose();
            resolve();
          });
        });
      });
    });
  });

  // Regression: relative poster URLs (e.g. `/api/posters/...`) must be
  // absolutized against the current origin so share consumers don't
  // reject them as crawler-unreachable.
  it('absolutizes a relative poster URL against the page origin', async () => {
    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const detailValue = makeEventDetail({
          poster_url: '/api/posters/abc-123.jpg',
        });
        const [detail] = createSignal<EventDetail | undefined>(detailValue);
        useEventShareMeta(detail);

        queueMicrotask(() => {
          expect(baseline.ogImage.content).toBe(
            'https://localpulse.nl/api/posters/abc-123.jpg',
          );
          expect(baseline.twitterImage.content).toBe(
            'https://localpulse.nl/api/posters/abc-123.jpg',
          );
          dispose();
          resolve();
        });
      });
    });
  });

  // Regression: when the event has a poster but its media row carries
  // no dimensions, the home 1200×630 baseline would describe the
  // event poster with the wrong aspect ratio. Backend SEO omits the
  // dimension tags in this case — the hook clears them to match.
  it('clears image-dimension tags when poster_media has no width or height', async () => {
    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const detailValue = makeEventDetail({
          poster_media: [
            makePosterMedia({
              width: null,
              height: null,
            }),
          ],
        });
        const [detail] = createSignal<EventDetail | undefined>(detailValue);
        useEventShareMeta(detail);

        queueMicrotask(() => {
          expect(baseline.ogImage.content).toBe(
            'https://cdn.example/poster-1.jpg',
          );
          expect(baseline.ogImageWidth.content).toBe('');
          expect(baseline.ogImageHeight.content).toBe('');
          dispose();
          resolve();
        });
      });
    });
  });

  // Regression: when the event has no poster_url, the home og:image
  // (logo) would advertise itself as the event's poster. Backend SEO
  // omits image tags entirely in this case — clear them client-side.
  it('clears image tags entirely when the event has no poster_url', async () => {
    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const detailValue = makeEventDetail({
          poster_url: '',
          poster_media: [],
        });
        const [detail] = createSignal<EventDetail | undefined>(detailValue);
        useEventShareMeta(detail);

        queueMicrotask(() => {
          expect(baseline.ogImage.content).toBe('');
          expect(baseline.twitterImage.content).toBe('');
          expect(baseline.ogImageWidth.content).toBe('');
          expect(baseline.ogImageHeight.content).toBe('');
          // twitter:card flips to text-only summary when no image
          expect(baseline.twitterCard.content).toBe('summary');
          // og:type still flips to "event"
          expect(baseline.ogType.content).toBe('event');
          // Title/description still flow through
          expect(baseline.ogTitle.content).toBe('Jazz Night at Tivoli');
          dispose();
          resolve();
        });
      });
    });
  });

  // Regression: `detail()` returning `undefined` is the loading
  // state — on hard-load the SEO route's event tags are already in
  // the head, and we must NOT clobber them with the home baseline.
  // Only restore on confirmed null (404/error).
  it('does not touch tags while detail is still loading (undefined)', async () => {
    // Pre-seed the head with event-specific tags (simulating SEO
    // hard-load output). Hook should leave them alone.
    baseline.ogImage.content = 'https://cdn.example/server-poster.jpg';
    baseline.ogTitle.content = 'Server Event Title';

    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const [detail] = createSignal<EventDetail | null | undefined>(
          undefined,
        );
        useEventShareMeta(detail);

        queueMicrotask(() => {
          expect(baseline.ogImage.content).toBe(
            'https://cdn.example/server-poster.jpg',
          );
          expect(baseline.ogTitle.content).toBe('Server Event Title');
          dispose();
          resolve();
        });
      });
    });
  });

  it('keeps link[rel="canonical"] in sync with the event URL and restores on cleanup', async () => {
    const canonical = document.createElement('link');
    canonical.rel = 'canonical';
    canonical.href = BASELINE_URL;
    document.head.appendChild(canonical);

    await new Promise<void>((resolve) => {
      createRoot((dispose) => {
        const [detail] = createSignal<EventDetail | null | undefined>(
          makeEventDetail(),
        );
        useEventShareMeta(detail);

        queueMicrotask(() => {
          expect(canonical.href).toBe(baseline.ogUrl.content);
          expect(canonical.href).toContain('/events/');
          dispose();
          expect(canonical.href).toBe(BASELINE_URL);
          resolve();
        });
      });
    });
  });
});
