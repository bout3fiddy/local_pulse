import { Show, type Accessor, type Resource } from 'solid-js';
import type { EventDetail, PosterMedia } from '@localpulse/api-contracts';
import Spinner from '@/design-system/primitives/Spinner';
import PosterMediaGallery from '@/components/PosterMediaGallery';

interface EventPagePosterPanelProps {
  detail: Resource<EventDetail | null>;
  title: Accessor<string>;
  posterUrl: Accessor<string>;
  posterMedia: Accessor<PosterMedia[]>;
  onLightboxOpen: (src: string) => void;
}

export default function EventPagePosterPanel(props: EventPagePosterPanelProps) {
  return (
    <div
      style={{
        display: 'flex',
        'flex-direction': 'column',
        gap: '16px',
        'flex-shrink': '0',
      }}
    >
      <div class="event-page-poster" style={{ position: 'relative' }}>
        <Show
          when={props.detail()}
          fallback={
            <div class="flex items-center justify-center w-full h-full">
              <Spinner size="md" />
            </div>
          }
        >
          <PosterMediaGallery
            media={props.posterMedia()}
            fallbackUrl={props.posterUrl()}
            title={props.title()}
            showNavigation={true}
            surface="detail"
            eagerFirstMedia={true}
            onImageClick={props.onLightboxOpen}
          />
        </Show>
      </div>
    </div>
  );
}
