import { Show, createMemo } from 'solid-js';
import type { EventSummary } from '@/types/event';
import { getDisplayLocation } from '@/utils/event';
import { useImageLoader } from '@/hooks/useImageLoader';
import { ImageIcon } from '@/components/icons';
import { DateBadge } from '@/components/ui';
import { buildPosterGridSources } from '@/utils/imageSources';
import LikeButton from '@/components/LikeButton';
import PosterMediaGallery from '@/components/PosterMediaGallery';

interface PosterImageProps {
  event: EventSummary;
  class?: string;
  dateBadgeSize?: 'default' | 'sm';
  showLikeButton?: boolean;
  showCityBadge?: boolean;
  viewTransitionName?: string;
}

function PosterImage(props: PosterImageProps) {
  const image = useImageLoader();

  const displayLocation = createMemo(() => getDisplayLocation(props.event));
  const posterSources = createMemo(() => buildPosterGridSources(props.event.poster_url));
  const hasGallery = createMemo(() => (props.event.poster_media ?? []).length > 0);

  return (
    <div class={`poster-image-panel ${props.class ?? ''}`}>
      <div class="poster-image-frame">
        <Show
          when={hasGallery()}
          fallback={(
            <>
              <Show when={!image.error()}>
                <img
                  src={posterSources().src}
                  srcSet={posterSources().srcSet}
                  sizes={posterSources().sizes}
                  alt={props.event.title}
                  loading="lazy"
                  decoding="async"
                  onLoad={image.onLoad}
                  onError={image.onError}
                  class="poster-card-img"
                  style={
                    props.viewTransitionName
                      ? { 'view-transition-name': props.viewTransitionName }
                      : undefined
                  }
                  classList={{
                    'opacity-100': image.loaded(),
                    'opacity-0': !image.loaded(),
                  }}
                />
              </Show>

              <Show when={!image.loaded() && !image.error()}>
                <div class="poster-loading" />
              </Show>

              <Show when={image.error()}>
                <div class="absolute inset-0 flex flex-col items-center justify-center gap-2 text-fg-tertiary">
                  <ImageIcon class="size-12" />
                  <span class="text-xs">Image unavailable</span>
                </div>
              </Show>
            </>
          )}
        >
          <PosterMediaGallery
            media={props.event.poster_media}
            fallbackUrl={props.event.poster_url}
            title={props.event.title}
            viewTransitionName={props.viewTransitionName}
            showNavigation
          />
        </Show>

        <DateBadge
          datetime={props.event.event_datetime}
          datetimes={props.event.event_datetimes}
          showTba
          size={props.dateBadgeSize}
        />

        <Show when={props.showCityBadge !== false && displayLocation()}>
          <div class="absolute bottom-4 left-4 z-[2]">
            <span class="venue-badge-city">{displayLocation()}</span>
          </div>
        </Show>

        <Show when={props.showLikeButton}>
          <div
            class="poster-like-button"
            onClick={(e) => e.stopPropagation()}
            onKeyDown={(e) => e.stopPropagation()}
          >
            <LikeButton
              posterId={props.event.poster_id}
              variant="icon-only"
              enableAutoFetch={false}
            />
          </div>
        </Show>
      </div>
    </div>
  );
}

export default PosterImage;
