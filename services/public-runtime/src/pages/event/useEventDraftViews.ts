import { type Accessor, type Resource, createMemo } from 'solid-js';
import type { useParams } from '@solidjs/router';
import type { EventDateRange, EventDetail, EventSummary, PosterMedia } from '@localpulse/api-contracts';
import { createEventSummaryFromDetail } from '@/utils/event';
import { createCitySlug } from '@/utils/eventSlug';
import { safeUrl } from '@/utils/url';
import { extractEmbedUrls } from '@/lib/embeds';
import {
  formatEventKindSentenceCase,
  formatEventRowPrice,
  formatSlugAsName,
} from '@/pages/catalog/catalogTimeUtils';
import {
  buildGoogleMapsSearchUrl,
  buildPosterMediaSeed,
  collectEventTags,
  extractAboutParagraphs,
  extractHostname,
} from './eventPageUtils';

type EventPageParams = ReturnType<
  typeof useParams<{ eventSlug: string; citySlug?: string }>
>;

export interface EventDraftViews {
  eventSummary: Accessor<EventSummary | null>;
  title: Accessor<string>;
  posterUrl: Accessor<string>;
  posterMedia: Accessor<PosterMedia[]>;
  effectiveRanges: Accessor<EventDateRange[]>;
  venueName: Accessor<string | null>;
  venueCity: Accessor<string | null>;
  citySlug: Accessor<string | null>;
  venueMapsUrl: Accessor<string | null>;
  ticketingUrl: Accessor<string | null>;
  ticketingHost: Accessor<string | null>;
  price: Accessor<{ text: string; muted: boolean }>;
  kindLabel: Accessor<string>;
  tags: Accessor<string[]>;
  statusText: Accessor<string | null>;
  isTicketUnavailable: Accessor<boolean>;
  aboutParagraphs: Accessor<string[]>;
  lineupText: Accessor<string | null>;
  performers: Accessor<string[]>;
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

  const effectiveRanges = createMemo<EventDateRange[]>(() => {
    const d = detail();
    if (!d) return [];
    const api = d.event.event_datetime_ranges ?? null;
    if (api && api.length > 0) return api;
    const dts = d.event.event_datetimes ?? null;
    if (dts && dts.length > 0) return dts.map((start) => ({ start }));
    const dt = d.event.event_datetime ?? null;
    if (dt) return [{ start: dt }];
    return [];
  });

  const venueName = createMemo(() => eventSummary()?.venue_name ?? null);

  const venueCity = createMemo(() => {
    const rawVenueCity = eventSummary()?.venue_city ?? null;
    if (params.citySlug) {
      if (rawVenueCity && createCitySlug(rawVenueCity) === params.citySlug) {
        return rawVenueCity;
      }
      return formatSlugAsName(params.citySlug);
    }
    return rawVenueCity;
  });

  const citySlug = createMemo(() => {
    if (params.citySlug) return params.citySlug;
    return createCitySlug(venueCity());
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

  const ticketingHost = createMemo(() => extractHostname(ticketingUrl()));

  const price = createMemo(() =>
    formatEventRowPrice((detail()?.event.pricing ?? null) as EventSummary['pricing']),
  );

  const kindLabel = createMemo(() =>
    formatEventKindSentenceCase(detail()?.event.event_type),
  );

  const tags = createMemo(() => (detail() ? collectEventTags(detail()!) : []));

  const statusText = createMemo(() => {
    const ev = detail()?.event;
    if (!ev) return null;
    const flags: string[] = [];
    if (ev.is_cancelled) flags.push('Cancelled');
    if (ev.is_sold_out) flags.push('Sold out');
    if (ev.is_postponed) flags.push('Postponed');
    return flags.length > 0 ? flags.join(', ') : null;
  });

  const isTicketUnavailable = createMemo(() => {
    const ev = detail()?.event;
    return Boolean(ev?.is_sold_out || ev?.is_cancelled);
  });

  const aboutParagraphs = createMemo(() =>
    detail() ? extractAboutParagraphs(detail()!) : [],
  );

  const lineupText = createMemo(() => {
    const text = detail()?.event.lineup_text?.trim();
    return text || null;
  });

  const performers = createMemo(() =>
    (detail()?.event.performers ?? []).filter((p): p is string => Boolean(p && p.trim())),
  );

  const embedUrls = createMemo(() =>
    detail() ? extractEmbedUrls(detail()!) : [],
  );

  return {
    eventSummary,
    title,
    posterUrl,
    posterMedia,
    effectiveRanges,
    venueName,
    venueCity,
    citySlug,
    venueMapsUrl,
    ticketingUrl,
    ticketingHost,
    price,
    kindLabel,
    tags,
    statusText,
    isTicketUnavailable,
    aboutParagraphs,
    lineupText,
    performers,
    embedUrls,
  };
}
