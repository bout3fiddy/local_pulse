/**
 * Shared event page bootstrap for SEO route variants.
 *
 * Both `/events/e/[eventSlug]` and `/events/[citySlug]/e/[eventSlug]` use the
 * same load-payload → redirect-check → render pipeline. This module owns that
 * pipeline once so the two route files stay thin adapters.
 */

import { createAsync, redirect, useLocation } from "@solidjs/router";
import { Show, type JSX } from "solid-js";
import EventSeoPage from "~/components/EventSeoPage";
import SeoNotFound from "~/components/SeoNotFound";
import { fetchSeoEventPayload, resolveCanonicalRedirectPath } from "~/lib/seoApi";

/**
 * Load and optionally redirect an SEO event payload.
 *
 * Shared by both city and non-city route variants. The `citySlug` parameter is
 * forwarded to the API — when undefined the API resolves by event slug alone.
 */
export async function loadEventPayload(
  eventSlug: string,
  requestPath: string,
  citySlug?: string,
) {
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
}

/**
 * Render the canonical event SEO page with async payload resolution.
 */
export function EventPageContent(props: {
  eventSlug: () => string;
  citySlug?: () => string | undefined;
}): JSX.Element {
  const location = useLocation();
  const payload = createAsync(
    async () => {
      const slug = props.eventSlug();
      if (!slug) return null;
      return loadEventPayload(slug, location.pathname, props.citySlug?.());
    },
    { deferStream: true },
  );

  return (
    <Show when={payload()} fallback={<SeoNotFound />}>
      {(value) => <EventSeoPage payload={value()} />}
    </Show>
  );
}
