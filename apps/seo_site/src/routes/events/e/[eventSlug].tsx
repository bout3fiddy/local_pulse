import { createAsync, type RouteDefinition, useParams } from "@solidjs/router";
import { Show } from "solid-js";
import EventSeoPage from "~/components/EventSeoPage";
import SeoNotFound from "~/components/SeoNotFound";
import { fetchSeoEventPayload } from "~/lib/seoApi";

export const route = {
  preload: ({ params }) =>
    params.eventSlug ? fetchSeoEventPayload(params.eventSlug) : Promise.resolve(null),
} satisfies RouteDefinition;

export default function EventSeoRoute() {
  const params = useParams<{ eventSlug: string }>();
  const eventSlug = () => params.eventSlug ?? "";
  const payload = createAsync(async () => {
    if (!eventSlug()) return null;
    return fetchSeoEventPayload(eventSlug());
  }, { deferStream: true });

  return (
    <Show when={payload()} fallback={<SeoNotFound />}>
      {(value) => <EventSeoPage payload={value()} />}
    </Show>
  );
}
