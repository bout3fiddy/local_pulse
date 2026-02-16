import { createAsync, redirect, type RouteDefinition, useLocation, useParams } from "@solidjs/router";
import { Show } from "solid-js";
import EventSeoPage from "~/components/EventSeoPage";
import SeoNotFound from "~/components/SeoNotFound";
import { fetchSeoEventPayload, resolveCanonicalRedirectPath } from "~/lib/seoApi";

async function loadEventPayload(
  citySlug: string | undefined,
  eventSlug: string,
  requestPath: string,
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

export const route = {
  preload: ({ params, location }) =>
    params.eventSlug
      ? loadEventPayload(params.citySlug, params.eventSlug, location.pathname)
      : Promise.resolve(null),
} satisfies RouteDefinition;

export default function EventSeoRouteByCity() {
  const params = useParams<{ citySlug: string; eventSlug: string }>();
  const location = useLocation();
  const eventSlug = () => params.eventSlug ?? "";
  const citySlug = () => params.citySlug ?? undefined;
  const payload = createAsync(async () => {
    if (!eventSlug()) return null;
    return loadEventPayload(citySlug(), eventSlug(), location.pathname);
  }, { deferStream: true });

  return (
    <Show when={payload()} fallback={<SeoNotFound />}>
      {(value) => <EventSeoPage payload={value()} />}
    </Show>
  );
}
