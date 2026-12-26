import { type Accessor, type Resource, createMemo } from 'solid-js';
import type { useParams } from '@solidjs/router';
import type { EventDetail, EventSummary, PosterMedia } from '@localpulse/api-contracts';
import { createEventSummaryFromDetail } from '@/utils/event';
import { formatPricingLabel, type PricingPayload } from '@/utils/pricing';
import { safeUrl } from '@/utils/url';
import { extractEmbedUrls } from '@/lib/embeds';
import {
  buildGoogleMapsSearchUrl,
  buildPosterMediaSeed,
  collectEventTags,
  extractAboutParagraphs,
} from './eventPageUtils';

type EventPageParams = ReturnType<
  typeof useParams<{ eventSlug: string; citySlug?: string }>
>;

export interface EventDraftViews {
  eventSummary: Accessor<EventSummary | null>;
  title: Accessor<string>;
  posterUrl: Accessor<string>;
  posterMedia: Accessor<PosterMedia[]>;
  datetime: Accessor<string | null>;
  datetimes: Accessor<string[] | null>;
  effectiveRanges: Accessor<Array<{ start: string; stop?: string | null }>>;
  venueName: Accessor<string | null>;
  venueCity: Accessor<string | null>;
  venueMapsUrl: Accessor<string | null>;
  ticketingUrl: Accessor<string | null>;
  pricingLabel: Accessor<string | null>;
  tags: Accessor<string[]>;
  currentEventType: Accessor<string | null>;
  hasStatusFlags: Accessor<boolean>;
  aboutParagraphs: Accessor<string[]>;
  aboutExtraParagraphs: Accessor<string[]>;
  embedUrls: Accessor<string[]>;
}

/**
 * Read-only view-model for `EventPage`.
 */
export function useEventDraftViews(
  detail: Resource<EventDetail | null>,
  params: EventPageParams,
): EventDraftViews {
  const eventSummary = createMemo<EventSummary | null>(() => {
    const d = detail();
    return d ? createEventSummaryFromDetail(d) : null;
  });

  const title = createMemo(() => detail()?.event.title ?? '');
  const posterUrl = createMemo(() => detail()?.poster_url ?? '');

  const posterMedia = createMemo<PosterMedia[]>(() => {
    const media = detail()?.poster_media ?? [];
    if (media.length > 0) return media;
    const seed = buildPosterMediaSeed({
      posterId: detail()?.poster.poster_id ?? null,
      posterUrl: posterUrl(),
      existingMedia: media,
    });
    return seed ? [seed] : [];
  });

  const datetime = createMemo(() => detail()?.event.event_datetime ?? null);
  const datetimes = createMemo(() => detail()?.event.event_datetimes ?? null);

  const effectiveRanges = createMemo<
    Array<{ start: string; stop?: string | null }>
  >(() => {
    const api = detail()?.event.event_datetime_ranges ?? null;
    if (api && api.length > 0) return api;
    const dts = datetimes();
    if (dts && dts.length > 0) return dts.map((start) => ({ start }));
    const dt = datetime();
    if (dt) return [{ start: dt }];
    return [];
  });

  const venueName = createMemo(() => eventSummary()?.venue_name ?? null);

  const venueCity = createMemo(() => {
    const s = eventSummary();
    if (s?.venue_city) return s.venue_city;
    if (params.citySlug) {
      return params.citySlug
        .split('-')
        .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
        .join(' ');
    }
    return null;
  });

  const venueMapsUrl = createMemo(() => {
    const directUrl = eventSummary()?.venue_maps_url ?? detail()?.venue_maps_url;
    if (directUrl) return safeUrl(directUrl);
    const name = eventSummary()?.venue_name;
    if (!name) return null;
    return buildGoogleMapsSearchUrl(name, venueCity());
  });

  const ticketingUrl = createMemo(() =>
    safeUrl(detail()?.poster?.ticketing_url ?? ''),
  );

  const pricingLabel = createMemo(() =>
    formatPricingLabel(
      detail()?.event.pricing as PricingPayload | null | undefined,
    ),
  );

  const tags = createMemo(() => (detail() ? collectEventTags(detail()!) : []));
  const currentEventType = createMemo(() => detail()?.event.event_type ?? null);

  const hasStatusFlags = createMemo(() => {
    const d = detail();
    return (
      !!d?.event.is_cancelled ||
      !!d?.event.is_sold_out ||
      !!d?.event.is_postponed
    );
  });

  const aboutParagraphs = createMemo(() =>
    detail() ? extractAboutParagraphs(detail()!) : [],
  );

  const aboutExtraParagraphs = createMemo(() => aboutParagraphs().slice(1));

  const embedUrls = createMemo(() =>
    detail() ? extractEmbedUrls(detail()!) : [],
  );

  return {
    eventSummary,
    title,
    posterUrl,
    posterMedia,
    datetime,
    datetimes,
    effectiveRanges,
    venueName,
    venueCity,
    venueMapsUrl,
    ticketingUrl,
    pricingLabel,
    tags,
    currentEventType,
    hasStatusFlags,
    aboutParagraphs,
    aboutExtraParagraphs,
    embedUrls,
  };
}
