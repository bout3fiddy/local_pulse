import { createAsync, redirect, type RouteDefinition, useLocation, useParams } from "@solidjs/router";
import { Show } from "solid-js";
import EventSeoPage from "~/components/EventSeoPage";
import SeoNotFound from "~/components/SeoNotFound";
import { fetchSeoEventPayload, resolveCanonicalRedirectPath } from "~/lib/seoApi";

async function loadEventPayload(eventSlug: string, requestPath: string) {
  const payload = await fetchSeoEventPayload(eventSlug);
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
    params.eventSlug ? loadEventPayload(params.eventSlug, location.pathname) : Promise.resolve(null),
} satisfies RouteDefinition;

export default function EventSeoRoute() {
  const params = useParams<{ eventSlug: string }>();
  const location = useLocation();
  const eventSlug = () => params.eventSlug ?? "";
  const payload = createAsync(async () => {
    if (!eventSlug()) return null;
    return loadEventPayload(eventSlug(), location.pathname);
  }, { deferStream: true });

  return (
    <Show when={payload()} fallback={<SeoNotFound />}>
      {(value) => <EventSeoPage payload={value()} />}
    </Show>
  );
}
