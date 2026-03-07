import { type RouteDefinition, useParams } from "@solidjs/router";
import { EventPageContent, loadEventPayload } from "../_eventPageRoute";

export const route = {
  preload: ({ params, location }) =>
    params.eventSlug ? loadEventPayload(params.eventSlug, location.pathname) : Promise.resolve(null),
} satisfies RouteDefinition;

export default function EventSeoRoute() {
  const params = useParams<{ eventSlug: string }>();
  return <EventPageContent eventSlug={() => params.eventSlug ?? ""} />;
}
