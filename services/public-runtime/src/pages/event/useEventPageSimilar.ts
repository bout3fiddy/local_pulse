import { type Accessor, createEffect, createMemo, createResource, createSignal } from 'solid-js';
import type { useParams } from '@solidjs/router';
import type { EventDetail, EventSummary } from '@localpulse/api-contracts';
import { fetchEvents } from '@/lib/api/events';
import { createCitySlug } from '@/utils/eventSlug';

/**
 * "Similar events" sidebar data. Prefers events with the same event_type
 * (real similarity) and falls back to the venue-city feed when typed matches
 * are scarce — the returned `matchedByType` flag lets the sidebar pick an
 * honest section title.
 *
 * Stabilises the poster_id anchor across refetches so the sidebar doesn't
 * blink empty whenever `detail()` briefly drops to `null`.
 */
export function useEventPageSimilar(args: {
  detail: Accessor<EventDetail | null | undefined>;
  venueCity: Accessor<string | null>;
  params: ReturnType<typeof useParams<{ citySlug?: string; posterId?: string; eventSlug?: string }>>;
}) {
  // Prefer the URL's citySlug (always clean) over the detail's venue.city
  // field (frequently null). Fall back to slug-ifying the memoised venue city.
  const similarCity = createMemo(() => {
    if (args.params.citySlug) return args.params.citySlug;
    return createCitySlug(args.venueCity());
  });

  const [stablePosterId, setStablePosterId] = createSignal<string | null>(null);
  createEffect(() => {
    const d = args.detail();
    if (d?.poster.poster_id) setStablePosterId(d.poster.poster_id);
  });

  type SimilarEventsResult = {
    events: EventSummary[];
    matchedByType: boolean;
  };

  const [similarEventsResult] = createResource<
    SimilarEventsResult,
    { city: string; excludeId: string; eventType: string | null }
  >(
    () => {
      const pid = stablePosterId();
      if (!pid) return null;
      const city = similarCity();
      if (!city) return null;
      // Freeze on the saved event_type — editing the type in-place should
      // not churn this sidebar with a fresh query per keystroke.
      return { city, excludeId: pid, eventType: args.detail()?.event.event_type ?? null };
    },
    async (input) => {
      // A timestamp here would make every page view its own URL, so never a cache hit.
      const baseQuery = { city: input.city, limit: 8, time_intent: 'upcoming' as const };

      try {
        if (input.eventType) {
          const typed = await fetchEvents({ ...baseQuery, event_type: input.eventType });
          const typedMatches = typed.events.filter((e) => e.poster_id !== input.excludeId);
          if (typedMatches.length >= 2) {
            return { events: typedMatches.slice(0, 4), matchedByType: true };
          }
          // Too few typed matches — top up with the city feed, preferring typed first.
          const fallback = await fetchEvents(baseQuery);
          const seen = new Set(typedMatches.map((e) => e.poster_id));
          seen.add(input.excludeId);
          const padded = [
            ...typedMatches,
            ...fallback.events.filter((e) => !seen.has(e.poster_id)),
          ].slice(0, 4);
          return { events: padded, matchedByType: false };
        }

        const r = await fetchEvents(baseQuery);
        return {
          events: r.events.filter((e) => e.poster_id !== input.excludeId).slice(0, 4),
          matchedByType: false,
        };
      } catch {
        return { events: [], matchedByType: false };
      }
    },
    { initialValue: { events: [], matchedByType: false } },
  );

  const similarEvents = createMemo(() => similarEventsResult()?.events ?? []);
  const similarMatchedByType = createMemo(
    () => similarEventsResult()?.matchedByType ?? false,
  );

  return { similarEvents, similarMatchedByType };
}
