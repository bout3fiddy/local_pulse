import { createSignal } from 'solid-js';
import type { EventData } from '../data';
import { handleImageError } from '../utils/imageFallback';

interface PosterCardProps {
  event: EventData;
  onClick?: (event: EventData) => void;
}

export default function PosterCard(props: PosterCardProps) {
  const [liked, setLiked] = createSignal(false);

  const toggleLike = (e: MouseEvent) => {
    e.stopPropagation();
    setLiked(!liked());
  };

  const handleClick = () => {
    props.onClick?.(props.event);
  };

  return (
    <article
      class="poster-card group min-h-[380px]"
      onClick={handleClick}
    >
      <div class="relative aspect-poster overflow-hidden bg-bg-subtle flex-shrink-0">
        <img
          src={props.event.image}
          alt={props.event.title}
          class="poster-card-img"
          loading="lazy"
          onError={handleImageError}
        />

        <button
          type="button"
          onClick={toggleLike}
          class="like-button opacity-0 group-hover:opacity-100"
          aria-label={liked() ? 'Unlike' : 'Like'}
        >
          <span class={`pixel-heart ${liked() ? 'liked' : ''}`} />
        </button>

        <div class="date-badge">
          <span class="date-badge-month">{props.event.month}</span>
          <span class="date-badge-day">{props.event.day}</span>
        </div>

        <span class="absolute bottom-3 left-3 tag">{props.event.type}</span>
      </div>

      <div class="p-4 flex flex-col flex-1 min-h-[80px]">
        <h3 class="font-bold text-sm leading-snug mb-1 line-clamp-2 text-text-light">
          {props.event.title}
        </h3>
        <p class="text-xs text-text-muted line-clamp-1 mt-auto">
          {props.event.venue} · {props.event.city}
        </p>
      </div>
    </article>
  );
}
