import { createAsync, type RouteDefinition, useParams } from "@solidjs/router";
import { Show } from "solid-js";
import EventSeoPage from "~/components/EventSeoPage";
import SeoNotFound from "~/components/SeoNotFound";
import { fetchSeoEventPayload } from "~/lib/seoApi";

export const route = {
  preload: ({ params }) =>
    params.eventSlug
      ? fetchSeoEventPayload(params.eventSlug, params.citySlug)
      : Promise.resolve(null),
} satisfies RouteDefinition;

export default function EventSeoRouteByCity() {
  const params = useParams<{ citySlug: string; eventSlug: string }>();
  const eventSlug = () => params.eventSlug ?? "";
  const citySlug = () => params.citySlug ?? undefined;
  const payload = createAsync(async () => {
    if (!eventSlug()) return null;
    return fetchSeoEventPayload(eventSlug(), citySlug());
  }, { deferStream: true });

  return (
    <Show when={payload()} fallback={<SeoNotFound />}>
      {(value) => <EventSeoPage payload={value()} />}
    </Show>
  );
}
