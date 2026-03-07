/**
 * Shared event page bootstrap for SEO route variants.
 *
 * Both `/events/e/[eventSlug]` and `/events/[citySlug]/e/[eventSlug]` use the
 * same load-payload → redirect-check → render pipeline. This module owns that
 * pipeline once so the two route files stay thin adapters.
 *
 * Uses `query()` so that preload and render share a single cached async owner
 * per navigation — the payload is fetched once, not twice.
 */

import { createAsync, query, redirect, useLocation } from "@solidjs/router";
import { Show, type JSX } from "solid-js";
import EventSeoPage from "~/components/EventSeoPage";
import SeoNotFound from "~/components/SeoNotFound";
import { fetchSeoEventPayload, resolveCanonicalRedirectPath } from "~/lib/seoApi";

/**
 * Cached async owner for SEO event payloads.
 *
 * Shared by preload and render. The router deduplicates calls with the same
 * arguments during a single navigation so the fetch runs once.
 */
export const getEventPayload = query(
  async (eventSlug: string, requestPath: string, citySlug?: string) => {
    const payload = await fetchSeoEventPayload(eventSlug, citySlug);
    if (!payload) return null;

    const redirectPath = resolveCanonicalRedirectPath(
      requestPath,
      payload.canonical_path,
    );
    if (redirectPath) {
      throw redirect(redirectPath, 308);
    }

    return payload;
  },
  "seo-event-payload",
);

/**
 * Render the canonical event SEO page with async payload resolution.
 */
export function EventPageContent(props: {
  eventSlug: () => string;
  citySlug?: () => string | undefined;
}): JSX.Element {
  const location = useLocation();
  const payload = createAsync(
    () => {
      const slug = props.eventSlug();
      if (!slug) return Promise.resolve(null);
      return getEventPayload(slug, location.pathname, props.citySlug?.());
    },
    { deferStream: true },
  );

  return (
    <Show when={payload()} fallback={<SeoNotFound />}>
      {(value) => <EventSeoPage payload={value()} />}
    </Show>
  );
}
