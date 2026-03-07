import { type RouteDefinition, useParams } from "@solidjs/router";
import { EventPageContent, loadEventPayload } from "../../_eventPageRoute";

export const route = {
  preload: ({ params, location }) =>
    params.eventSlug
      ? loadEventPayload(params.eventSlug, location.pathname, params.citySlug)
      : Promise.resolve(null),
} satisfies RouteDefinition;

export default function EventSeoRouteByCity() {
  const params = useParams<{ citySlug: string; eventSlug: string }>();
  return (
    <EventPageContent
      eventSlug={() => params.eventSlug ?? ""}
      citySlug={() => params.citySlug ?? undefined}
    />
  );
}
