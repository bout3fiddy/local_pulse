import { Show, createEffect, createMemo, createSignal, on } from 'solid-js';
import type { EventSummary } from '@localpulse/api-contracts';
import { getDisplayLocation } from '@/utils/event';
import { useImageLoader } from '@/hooks/useImageLoader';
import { ImageIcon } from '@/components/icons';
import { buildPosterGridSources, posterDerivativesEnabled } from '@/utils/imageSources';
import LikeButton from '@/components/LikeButton';
import PosterMediaGallery from '@/components/PosterMediaGallery';

interface PosterImageProps {
  event: EventSummary;
  class?: string;
  showLikeButton?: boolean;
  showCityBadge?: boolean;
  eager?: boolean;
}

function PosterImage(props: PosterImageProps) {
  const image = useImageLoader();
  const [useFallback, setUseFallback] = createSignal(false);
  createEffect(on(() => props.event.poster_url, () => setUseFallback(false), { defer: true }));

  const displayLocation = createMemo(() => getDisplayLocation(props.event));
  const posterSources = createMemo(() =>
    useFallback() ? { src: props.event.poster_url } : buildPosterGridSources(props.event.poster_url),
  );
  const hasGallery = createMemo(() => (props.event.poster_media ?? []).length > 0);

  const handleImgError = () => {
    if (posterDerivativesEnabled() && !useFallback()) {
      setUseFallback(true);
      return;
    }
    image.onError();
  };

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
                  loading={props.eager ? 'eager' : 'lazy'}
                  decoding={props.eager ? 'sync' : 'async'}
                  fetchpriority={props.eager ? 'high' : undefined}
                  onLoad={image.onLoad}
                  onError={handleImgError}
                  class="poster-card-img"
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
            showNavigation
            surface="card"
            eagerFirstMedia={props.eager}
          />
        </Show>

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
