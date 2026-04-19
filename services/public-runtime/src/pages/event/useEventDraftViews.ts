import { type Accessor, type Resource, createMemo } from 'solid-js';
import type { useParams } from '@solidjs/router';
import type { EventDetail, EventSummary, PosterMedia } from '@localpulse/api-contracts';
import type { EventPageEditSession } from './useEditSession';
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
  typeof useParams<{ eventSlug: string; citySlug?: string; posterId?: string }>
>;

export interface EventDraftViews {
  eventSummary: Accessor<EventSummary | null>;
  title: Accessor<string>;
  posterUrl: Accessor<string>;
  posterMedia: Accessor<PosterMedia[]>;
  datetime: Accessor<string | null>;
  datetimes: Accessor<string[] | null>;
  detailRanges: Accessor<Array<{ start: string; stop?: string | null }> | null>;
  effectiveRanges: Accessor<Array<{ start: string; stop?: string | null }>>;
  effectiveDatetime: Accessor<string | null>;
  effectiveDatetimes: Accessor<string[] | null>;
  venueName: Accessor<string | null>;
  venueCity: Accessor<string | null>;
  venueMapsUrl: Accessor<string | null>;
  ticketingUrl: Accessor<string | null>;
  pricingLabel: Accessor<string | null>;
  pricingDraft: Accessor<PricingPayload>;
  tags: Accessor<string[]>;
  currentEventType: Accessor<string | null>;
  editableTags: Accessor<string[]>;
  hasStatusFlags: Accessor<boolean>;
  aboutParagraphs: Accessor<string[]>;
  aboutExtraParagraphs: Accessor<string[]>;
  descriptionEditorValue: Accessor<string>;
  embedUrls: Accessor<string[]>;
}

/**
 * Draft-aware view-model for the live `EventPage`. Every memo reads from
 * `detail()` plus (when editing) `editSession.draft()` so the UI reflects
 * pending edits instantly without re-saving.
 */
export function useEventDraftViews(
  detail: Resource<EventDetail | null>,
  editSession: EventPageEditSession,
  params: EventPageParams,
): EventDraftViews {
  const eventSummary = createMemo<EventSummary | null>(() => {
    const d = detail();
    return d ? createEventSummaryFromDetail(d) : null;
  });

  const title = createMemo(() => {
    const draftTitle = editSession.draft().title;
    if (editSession.isEditing() && draftTitle !== undefined) return draftTitle ?? '';
    return detail()?.event.title ?? '';
  });

  const posterUrl = createMemo(() => detail()?.poster_url ?? '');

  // `buildPosterMediaSeed` synthesises a one-item collection from the legacy
  // top-level `poster_url` — only used when the backend has no `poster_media`
  // rows for this poster yet.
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
  const detailRanges = createMemo(
    () => detail()?.event.event_datetime_ranges ?? null,
  );

  /**
   * Canonical ranges for edit/display: prefers draft edits, falls back to API
   * ranges, and synthesises ranges from the legacy `event_datetime` /
   * `event_datetimes` fields so legacy events still open in the range editor.
   */
  const effectiveRanges = createMemo<
    Array<{ start: string; stop?: string | null }>
  >(() => {
    const draftRanges = editSession.draft().event_datetime_ranges;
    if (draftRanges !== undefined) return draftRanges ?? [];
    const api = detailRanges();
    if (api && api.length > 0) return api;
    const dts = datetimes();
    if (dts && dts.length > 0) return dts.map((start) => ({ start }));
    const dt = datetime();
    if (dt) return [{ start: dt }];
    return [];
  });

  // Draft-aware date memos — prefer draft ranges (then legacy flat fields)
  // when editing, for instant DateBadge feedback.
  const effectiveDatetimes = createMemo<string[] | null>(() => {
    if (!editSession.isEditing()) return datetimes();
    const draftRanges = editSession.draft().event_datetime_ranges;
    if (draftRanges !== undefined) {
      return draftRanges && draftRanges.length > 0
        ? draftRanges.map((r) => r.start).filter((s): s is string => !!s)
        : null;
    }
    const draftDts = editSession.draft().event_datetimes;
    if (draftDts !== undefined) return draftDts;
    const draftDt = editSession.draft().event_datetime;
    if (draftDt !== undefined) return draftDt ? [draftDt] : null;
    return datetimes();
  });

  const effectiveDatetime = createMemo<string | null>(() => {
    if (!editSession.isEditing()) return datetime();
    const draftRanges = editSession.draft().event_datetime_ranges;
    if (draftRanges !== undefined) return draftRanges?.[0]?.start ?? null;
    const draftDts = editSession.draft().event_datetimes;
    if (draftDts !== undefined) return draftDts?.[0] ?? null;
    const draftDt = editSession.draft().event_datetime;
    if (draftDt !== undefined) return draftDt;
    return datetime();
  });

  const venueName = createMemo(() => {
    if (editSession.isEditing()) {
      const draftName = editSession.draft().venue_name;
      if (draftName !== undefined) return draftName;
    }
    return eventSummary()?.venue_name ?? null;
  });

  const venueCity = createMemo(() => {
    if (editSession.isEditing()) {
      const draftCity = editSession.draft().venue_city;
      if (draftCity !== undefined) return draftCity;
    }
    const s = eventSummary();
    if (s?.venue_city) return s.venue_city;
    // Use city slug from URL (clean, no postal codes) — convert hyphens to
    // spaces and title-case.
    if (params.citySlug) {
      return params.citySlug
        .split('-')
        .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
        .join(' ');
    }
    return null;
  });

  const venueMapsUrl = createMemo(() => {
    // Sanitize any user-supplied venue_maps_url — otherwise a
    // `javascript:` URL would end up in the rendered `<a href>` in
    // EventPageVenueRow and fire on click. `safeUrl` returns null on
    // unsafe schemes so the caller hides the link.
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

  const pricingDraft = createMemo<PricingPayload>(() => {
    const draft = editSession.draft().pricing as PricingPayload | undefined;
    return draft ?? (detail()?.event.pricing as PricingPayload) ?? {};
  });

  const tags = createMemo(() => (detail() ? collectEventTags(detail()!) : []));

  const currentEventType = createMemo(
    () => editSession.draft().event_type ?? detail()?.event.event_type ?? null,
  );

  const editableTags = createMemo(
    () => editSession.draft().tags ?? detail()?.event.tags ?? [],
  );

  const hasStatusFlags = createMemo(() => {
    const d = detail();
    return (
      editSession.isEditing() ||
      !!d?.event.is_cancelled ||
      !!d?.event.is_sold_out ||
      !!d?.event.is_postponed
    );
  });

  const aboutParagraphs = createMemo(() =>
    detail() ? extractAboutParagraphs(detail()!) : [],
  );

  const aboutExtraParagraphs = createMemo(() => {
    const draftParagraphs = editSession.draft().description_paragraphs;
    if (draftParagraphs !== undefined) return draftParagraphs ?? [];
    return aboutParagraphs().slice(1);
  });

  const descriptionEditorValue = createMemo(() => {
    const draftDescription = editSession.draft().description;
    if (draftDescription !== undefined) return draftDescription ?? '';
    return detail()?.event.description ?? aboutParagraphs()[0] ?? '';
  });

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
    detailRanges,
    effectiveRanges,
    effectiveDatetime,
    effectiveDatetimes,
    venueName,
    venueCity,
    venueMapsUrl,
    ticketingUrl,
    pricingLabel,
    pricingDraft,
    tags,
    currentEventType,
    editableTags,
    hasStatusFlags,
    aboutParagraphs,
    aboutExtraParagraphs,
    descriptionEditorValue,
    embedUrls,
  };
}
