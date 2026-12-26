import { Show } from 'solid-js';
import { A } from '@solidjs/router';
import type { CatalogListEvent } from '@localpulse/api-contracts';
import { createEventPath } from '@/utils/event';
import CatalogPoster from './CatalogPoster';
import {
  formatEventKindLabel,
  formatEventRowPrice,
  formatEventTimeOrEmpty,
  formatShortEventDate,
  getEventPrimaryIsoForDay,
} from './catalogTimeUtils';

interface CatalogEventRowProps {
  event: CatalogListEvent;
  dayKey?: string;
  showDate?: boolean;
  now?: Date;
}

export default function CatalogEventRow(props: CatalogEventRowProps) {
  const leadingLabel = () => {
    if (props.showDate) {
      const iso = props.event.event_datetime ?? props.event.event_datetimes?.[0] ?? null;
      return formatShortEventDate(iso, props.now);
    }
    const iso = props.dayKey
      ? getEventPrimaryIsoForDay(props.event, props.dayKey)
      : (props.event.event_datetime ?? props.event.event_datetimes?.[0] ?? null);
    return props.event.start_time_unknown ? 'Time?' : formatEventTimeOrEmpty(iso);
  };

  const leadingTitle = () =>
    props.event.start_time_unknown && !props.showDate ? 'Start time not found' : undefined;

  const kind = () => formatEventKindLabel(props.event.event_type);
  const price = () => formatEventRowPrice(props.event.pricing);

  return (
    <A
      href={createEventPath(props.event)}
      class="city-event-row"
      classList={{ 'city-event-row--dated': Boolean(props.showDate) }}
    >
      <span
        class="city-event-time catalog-tabular catalog-desktop-only"
        classList={{ 'city-event-time--date': Boolean(props.showDate) }}
        title={leadingTitle()}
      >
        {leadingLabel()}
      </span>

      <div class="city-event-thumb-wrap">
        <CatalogPoster src={props.event.poster_url} class="city-event-thumb" />
      </div>

      <div class="city-event-main">
        <div class="city-event-mobile-top catalog-mobile-only">
          <span class="city-event-mobile-time catalog-tabular" title={leadingTitle()}>{leadingLabel()}</span>
          <span class="city-event-mobile-price catalog-tabular">
            {price().text}
          </span>
        </div>
        <span class="city-event-title">{props.event.title}</span>
        <Show when={kind()}>
          <span class="city-event-kind catalog-desktop-only">{kind()}</span>
        </Show>
        <Show when={props.event.venue_name}>
          <span class="city-event-mobile-venue catalog-mobile-only">
            {props.event.venue_name}
          </span>
        </Show>
      </div>

      <span class="city-event-venue catalog-desktop-only">
        {props.event.venue_name ?? ''}
      </span>

      <span class="city-event-price catalog-tabular catalog-desktop-only">
        {price().text}
      </span>
    </A>
  );
}
