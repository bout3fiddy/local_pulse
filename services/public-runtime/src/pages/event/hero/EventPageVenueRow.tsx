import { Show, type Accessor } from 'solid-js';
import { LocationIcon } from '@/components/publish/entityIcons';

interface EventPageVenueRowProps {
  venueName: Accessor<string | null>;
  venueCity: Accessor<string | null>;
  venueMapsUrl: Accessor<string | null>;
}

export default function EventPageVenueRow(props: EventPageVenueRowProps) {
  return (
    <Show when={props.venueName()}>
      <div class="event-page-venue-row">
        <LocationIcon class="event-page-venue-icon" />
        <Show
          when={props.venueMapsUrl()}
          fallback={
            <>
              <span class="event-page-venue-name">{props.venueName()}</span>
              <Show when={props.venueCity()}>
                <span class="event-page-venue-city">, {props.venueCity()}</span>
              </Show>
            </>
          }
        >
          <a
            href={props.venueMapsUrl()!}
            target="_blank"
            rel="noopener noreferrer"
          >
            <span class="event-page-venue-name">{props.venueName()}</span>
          </a>
          <Show when={props.venueCity()}>
            <span class="event-page-venue-city">, {props.venueCity()}</span>
          </Show>
        </Show>
      </div>
    </Show>
  );
}
