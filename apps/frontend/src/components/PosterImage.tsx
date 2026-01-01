import { Show, createMemo, createSignal } from 'solid-js';
import type { EventSummary } from '@/types/event';
import { getDisplayLocation, getEventType } from '@/utils/event';
import { useImageLoader } from '@/hooks/useImageLoader';
import { ImageIcon } from '@/components/icons';
import DateBadge from '@/components/ui/DateBadge';

interface PosterImageProps {
  event: EventSummary;
  class?: string;
}

function PosterImage(props: PosterImageProps) {
  const image = useImageLoader();
  const [isLiked, setIsLiked] = createSignal(false);
  const [aspectRatio, setAspectRatio] = createSignal<number | null>(null);

  const eventType = createMemo(() => getEventType(props.event));
  const displayLocation = createMemo(() => getDisplayLocation(props.event));

  const handleLikeClick = (e: MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsLiked(!isLiked());
  };

  const handleImageLoad = (e: Event) => {
    image.onLoad();
    const target = e.currentTarget as HTMLImageElement;
    if (target.naturalWidth && target.naturalHeight) {
      setAspectRatio(target.naturalWidth / target.naturalHeight);
    }
  };

  const aspectStyle = () =>
    aspectRatio() ? { '--poster-aspect': aspectRatio()!.toString() } : undefined;

  return (
    <div class={`poster-image-panel ${props.class ?? ''}`} style={aspectStyle()}>
      <div class="poster-image-frame">
        <Show when={!image.error()}>
          <img
            src={props.event.poster_url}
            alt={props.event.title}
            loading="lazy"
            decoding="async"
            onLoad={handleImageLoad}
            onError={image.onError}
            class={`poster-card-img ${image.loaded() ? 'opacity-100' : 'opacity-0'}`}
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

        <DateBadge
          datetime={props.event.event_datetime}
          datetimes={props.event.event_datetimes}
          showTba
        />

        <Show when={displayLocation()}>
          <div class="absolute bottom-4 left-4 z-[2]">
            <span class="venue-badge-city">{displayLocation()}</span>
          </div>
        </Show>

        <button
          type="button"
          class={`like-button ${isLiked() ? 'liked' : ''}`}
          onClick={handleLikeClick}
          aria-label={isLiked() ? 'Unlike event' : 'Like event'}
        >
          <span class="pixel-heart" />
        </button>

        <Show when={eventType() || props.event.is_multi_day || props.event.is_recurring}>
          <div class="type-badge">
            <Show when={props.event.is_recurring}>
              <span class="tag tag-recurring">RECURRING</span>
            </Show>
            <Show when={props.event.is_multi_day && !props.event.is_recurring}>
              <span class="tag tag-multi-day">MULTI-DAY</span>
            </Show>
            <Show when={eventType()}>
              <span class="tag">{eventType()!.toUpperCase()}</span>
            </Show>
          </div>
        </Show>
      </div>
    </div>
  );
}

export default PosterImage;
