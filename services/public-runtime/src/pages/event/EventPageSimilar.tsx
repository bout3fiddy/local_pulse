import { For, Show } from 'solid-js';
import { A } from '@solidjs/router';
import type { EventSummary } from '@localpulse/api-contracts';
import CatalogEventRow from '@/pages/catalog/CatalogEventRow';

interface EventPageSimilarProps {
  events: EventSummary[];
  matchedByType: boolean;
  venueCity: string | null;
  citySlug: string | null;
}

export default function EventPageSimilar(props: EventPageSimilarProps) {
  const heading = () => {
    const city = props.venueCity;
    if (props.matchedByType) {
      return city ? `Similar events in ${city}` : 'Similar events';
    }
    return city ? `More in ${city}` : 'More events';
  };

  const allEventsHref = () => (props.citySlug ? `/cities/${props.citySlug}` : '/');
  const allEventsLabel = () =>
    props.venueCity ? `All events in ${props.venueCity}` : 'All cities';

  return (
    <Show when={props.events.length > 0}>
      <section class="event-page-similar ink-rule ink-rule--pulse">
        <h2 class="catalog-section-heading event-page-similar-heading">
          {heading()}
        </h2>
        <div class="event-page-similar-list ink-rule ink-rule--fine">
          <For each={props.events}>
            {(event) => <CatalogEventRow event={event} showDate={true} />}
          </For>
        </div>
        <div class="event-page-similar-footer">
          <A href={allEventsHref()} class="event-page-similar-all-link">
            {allEventsLabel()}
          </A>
        </div>
      </section>
    </Show>
  );
}
