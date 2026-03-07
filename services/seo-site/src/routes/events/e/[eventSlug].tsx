import { type RouteDefinition, useParams } from "@solidjs/router";
import { EventPageContent, getEventPayload } from "../_eventPageRoute";

export const route = {
  preload: ({ params, location }) =>
    params.eventSlug ? getEventPayload(params.eventSlug, location.pathname) : Promise.resolve(null),
} satisfies RouteDefinition;

export default function EventSeoRoute() {
  const params = useParams<{ eventSlug: string }>();
  return <EventPageContent eventSlug={() => params.eventSlug ?? ""} />;
}
