import { Show, type Accessor } from 'solid-js';
import { LocationIcon } from '@/components/publish/entityIcons';
import { AutocompleteInput } from '@/components/ui';
import { extractCityFromVenueSuggestion } from '@/utils/venueSuggestion';
import { fetchVenueAutocompleteSuggestions } from '@/utils/venueAutocomplete';

interface EventPageVenueRowProps {
  isEditing: Accessor<boolean>;
  venueName: Accessor<string | null>;
  venueCity: Accessor<string | null>;
  venueMapsUrl: Accessor<string | null>;
  onVenueNameChange: (value: string | null) => void;
  onVenueCityChange: (value: string) => void;
}

export default function EventPageVenueRow(props: EventPageVenueRowProps) {
  return (
    <Show when={props.venueName() || props.isEditing()}>
      <div class="event-page-venue-row">
        <LocationIcon class="event-page-venue-icon" />
        <Show
          when={props.isEditing()}
          fallback={
            <Show
              when={props.venueMapsUrl()}
              fallback={
                <>
                  <span class="event-page-venue-name">{props.venueName()}</span>
                  <Show when={props.venueCity()}>
                    <span>·</span>
                    <span class="event-page-venue-city">
                      {props.venueCity()}
                    </span>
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
                <span class="event-page-venue-city">
                  · {props.venueCity()}
                </span>
              </Show>
            </Show>
          }
        >
          <AutocompleteInput
            value={props.venueName() ?? ''}
            onValueChange={(value) => props.onVenueNameChange(value || null)}
            onSelectSuggestion={(s) => {
              const suggestionTitle = (s.title ?? s.value).trim();
              props.onVenueNameChange(suggestionTitle || s.value);
              const cityCandidate = extractCityFromVenueSuggestion(s.subtitle);
              if (cityCandidate) props.onVenueCityChange(cityCandidate);
            }}
            fetchSuggestions={fetchVenueAutocompleteSuggestions}
            placeholder="Venue name"
            class="event-page-venue-input"
          />
          <Show when={props.venueCity()}>
            <span class="event-page-venue-city">{props.venueCity()}</span>
          </Show>
        </Show>
      </div>
    </Show>
  );
}
