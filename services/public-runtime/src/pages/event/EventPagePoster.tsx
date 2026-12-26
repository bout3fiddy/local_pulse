import { Show, type Accessor } from 'solid-js';
import type { PosterMedia } from '@localpulse/api-contracts';
import PosterMediaGallery from '@/components/PosterMediaGallery';

interface EventPagePosterProps {
  title: Accessor<string>;
  posterUrl: Accessor<string>;
  posterMedia: Accessor<PosterMedia[]>;
  onLightboxOpen: (src: string) => void;
}

export default function EventPagePoster(props: EventPagePosterProps) {
  const hasPoster = () =>
    props.posterMedia().length > 0 || Boolean(props.posterUrl());

  return (
    <Show when={hasPoster()}>
      <div class="event-page-poster-wrap">
        <PosterMediaGallery
          media={props.posterMedia()}
          fallbackUrl={props.posterUrl()}
          title={props.title()}
          showNavigation={true}
          surface="detail"
          eagerFirstMedia={true}
          onImageClick={props.onLightboxOpen}
        />
      </div>
    </Show>
  );
}
