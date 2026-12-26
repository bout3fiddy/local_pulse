import { For, Show } from 'solid-js';
import { A } from '@solidjs/router';
import type { EventSummary } from '@localpulse/api-contracts';
import { ChevronRightIcon } from '@/components/publish/entityIcons';
import { createCitySlug } from '@/utils/eventSlug';
import { createEventPath, formatEventType } from '@/utils/event';
import { formatShortDateOrNull } from './eventPageUtils';

interface EventPageSidebarProps {
  events: EventSummary[];
  /** Label flips between "Similar Events" and "More in <city>" based on match quality. */
  matchedByType: boolean;
  venueCity: string | null;
  currentEventType: string | null;
  onNavigate: (href: string) => void;
}

export default function EventPageSidebar(props: EventPageSidebarProps) {
  const exploreHref = () => {
    const slug = createCitySlug(props.venueCity);
    return slug ? `/cities/${slug}` : '/';
  };

  return (
    <div class="event-page-sidebar">
      <Show when={props.events.length > 0}>
        <span class="event-page-section-label">
          {props.matchedByType
            ? 'Similar Events'
            : `More in ${props.venueCity ?? 'your city'}`}
        </span>
        <For each={props.events}>
          {(ev) => <SimilarEventRow event={ev} />}
        </For>
        <a
          class="event-page-explore-link"
          href={exploreHref()}
          onClick={(e) => {
            // Preserve modified-click behaviours (open in new tab, etc.) —
            // only intercept the plain-left-click case for SPA navigation.
            if (!e.metaKey && !e.ctrlKey && !e.shiftKey && e.button === 0) {
              e.preventDefault();
              props.onNavigate(exploreHref());
            }
          }}
        >
          Explore similar <ChevronRightIcon />
        </a>
      </Show>
    </div>
  );
}

function SimilarEventRow(props: { event: EventSummary }) {
  const eventPath = () => createEventPath(props.event);

  const venueMeta = () => {
    const parts: string[] = [];
    if (props.event.venue_name) parts.push(props.event.venue_name);
    const d = formatShortDateOrNull(props.event.event_datetime);
    if (d) parts.push(d);
    return parts.join(' · ');
  };

  const tagLine = () => {
    const tags: string[] = [];
    if (props.event.event_type) {
      tags.push(
        formatEventType(props.event.event_type) ?? props.event.event_type,
      );
    }
    // Pick up to two non-redundant extra tags beyond the event type.
    props.event.tags?.slice(0, 2).forEach((t) => {
      if (!tags.some((x) => x.toLowerCase() === t.toLowerCase())) tags.push(t);
    });
    return tags.slice(0, 2).join(' · ');
  };

  return (
    <A class="event-page-similar-row" href={eventPath()}>
      <div class="event-page-similar-thumb">
        <Show when={props.event.poster_url}>
          <img
            src={props.event.poster_url}
            alt={props.event.title}
            loading="lazy"
          />
        </Show>
      </div>
      <div class="event-page-similar-info">
        <span class="event-page-similar-title">{props.event.title}</span>
        <Show when={venueMeta()}>
          <span class="event-page-similar-meta">{venueMeta()}</span>
        </Show>
        <Show when={tagLine()}>
          <span class="event-page-similar-tags">{tagLine()}</span>
        </Show>
      </div>
    </A>
  );
}
