import { Show } from 'solid-js';
import type { PosterMedia } from '@/types/event';
import PosterMediaGallery from '@/components/PosterMediaGallery';
import { DateBadge } from '@/components/ui';

interface EventExpansionPosterPaneProps {
  posterId: string;
  posterUrl: string;
  posterMedia: PosterMedia[] | null | undefined;
  title: string;
  datetime: string | null;
  datetimes: string[] | null;
  displayLocation?: string | null;
  eventType?: string | null;
}

function EventExpansionPosterPane(props: EventExpansionPosterPaneProps) {
  return (
    <div class="relative overflow-hidden bg-bg-secondary">
      <div class="relative w-full h-full">
        <PosterMediaGallery
          media={props.posterMedia}
          fallbackUrl={props.posterUrl}
          title={props.title}
          surface="detail"
        />

        <DateBadge datetime={props.datetime} datetimes={props.datetimes} />

        <Show when={props.displayLocation}>
          <div class="expansion-bottom-badge absolute bottom-4 left-4 z-[2] px-4 py-2 font-mono text-sm font-bold uppercase tracking-wide bg-accent-blue text-bg-primary rounded shadow-soft-sm">
            <span>{props.displayLocation}</span>
          </div>
        </Show>

        <Show when={props.eventType}>
          <div class="expansion-bottom-badge absolute bottom-4 right-4 z-[2] px-4 py-2 font-mono text-sm font-bold uppercase tracking-wide bg-accent-cyan text-bg-primary rounded shadow-soft-sm">
            <span>{props.eventType}</span>
          </div>
        </Show>
      </div>
    </div>
  );
}

export default EventExpansionPosterPane;
