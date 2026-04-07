import { render } from '@solidjs/testing-library';
import { Route, Router } from '@solidjs/router';
import type { JSX } from 'solid-js';
import type { EventSummary, EventsResponse } from '@/types/event';

export function buildLandingEvent(
  posterId: string,
  title = `Event ${posterId}`,
  eventDate: string | null = null,
  eventType: string | null = null
): EventSummary {
  return {
    poster_id: posterId,
    title,
    schedule: null,
    event_datetime: eventDate,
    event_datetimes: null,
    location: null,
    venue_name: null,
    venue_city: null,
    venue_maps_url: null,
    performers: null,
    pricing: null,
    overall_theme: null,
    atmosphere: null,
    atmosphere_tags: null,
    event_type: eventType,
    poster_url: `/api/posters/${posterId}.jpg`,
    poster_media: [],
    is_recurring: false,
    recurrence_pattern: null,
    is_multi_day: false,
    is_series_instance: false,
    series_name: null,
    is_rejected: false,
    rejection_reason: null,
    rejection_details: null,
  };
}

export function buildLandingEventsResponse(events: EventSummary[]): EventsResponse {
  return {
    events,
    count: events.length,
    has_more: false,
  };
}

export function renderLandingView(view: () => JSX.Element) {
  return render(() => (
    <Router root={(props) => props.children}>
      <Route path="*" component={() => view()} />
    </Router>
  ));
}
