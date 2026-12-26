import { For, Show, createMemo, createSignal } from 'solid-js';
import { A } from '@solidjs/router';
import type { EventSummary } from '@localpulse/api-contracts';
import { createEventPath } from '@/utils/event';
import CatalogPoster from './CatalogPoster';
import {
  chunkIntoRows,
  clampPosterRatio,
  formatEventTimeOrEmpty,
  formatVenueLine,
  getEventPrimaryIsoForDay,
} from './catalogTimeUtils';

const POSTERS_PER_ROW = 3;

/** Used until the image reports its own size; the feed carries no dimensions. */
const FALLBACK_POSTER_RATIO = 16 / 9;

function TonightPosterCard(props: { event: EventSummary; dayKey: string }) {
  const [ratio, setRatio] = createSignal(FALLBACK_POSTER_RATIO);
  const time = () =>
    formatEventTimeOrEmpty(getEventPrimaryIsoForDay(props.event, props.dayKey));
  const venueLine = () => formatVenueLine(props.event.venue_name, props.event.venue_city);

  return (
    <A
      href={createEventPath(props.event)}
      class="catalog-tonight-card"
      style={{ '--poster-ratio': String(ratio()) }}
    >
      <div class="catalog-tonight-poster-wrap">
        <CatalogPoster
          src={props.event.poster_url}
          class="catalog-tonight-poster"
          onSize={(width, height) =>
            setRatio(clampPosterRatio(width, height) ?? FALLBACK_POSTER_RATIO)
          }
        />
      </div>
      <div class="catalog-tonight-card-info">
        <Show when={time()}>
          <span class="catalog-tonight-time catalog-tabular">{time()}</span>
        </Show>
        <span class="catalog-tonight-title">{props.event.title}</span>
        <Show when={venueLine()}>
          <span class="catalog-tonight-venue">{venueLine()}</span>
        </Show>
      </div>
    </A>
  );
}

/**
 * Poster rows where every poster keeps its own aspect ratio and all posters in
 * a row share one height. Widths come from `--poster-ratio` in `_catalog.css`.
 */
export default function TonightPosters(props: { events: EventSummary[]; dayKey: string }) {
  const rows = createMemo(() => chunkIntoRows(props.events, POSTERS_PER_ROW));

  return (
    <div class="catalog-tonight-rows">
      <For each={rows()}>
        {(row) => (
          <div
            class="catalog-tonight-row"
            classList={{ 'catalog-tonight-row--partial': row.length < POSTERS_PER_ROW }}
          >
            <For each={row}>{(event) => <TonightPosterCard event={event} dayKey={props.dayKey} />}</For>
          </div>
        )}
      </For>
    </div>
  );
}
