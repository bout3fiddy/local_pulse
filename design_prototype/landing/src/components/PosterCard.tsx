import { createSignal } from 'solid-js';
import type { EventData } from '../data';
import { handleImageError } from '../utils/imageFallback';

interface PosterCardProps {
  event: EventData;
}

const POSTER_RATIOS: Record<NonNullable<EventData['posterSize']>, string> = {
  tall: '2 / 3',
  square: '1 / 1',
  wide: '3 / 2',
  panorama: '16 / 9',
};

export default function PosterCard(props: PosterCardProps) {
  const [liked, setLiked] = createSignal(false);
  const posterRatio = () => POSTER_RATIOS[props.event.posterSize ?? 'tall'];

  const toggleLike = (e: MouseEvent) => {
    e.stopPropagation();
    setLiked(!liked());
  };

  return (
    <article class="group bg-bg-card rounded-[--radius-md] overflow-hidden shadow-[--shadow-card] border border-border-subtle hover:shadow-[--shadow-hover] hover:border-border transition-shadow duration-300 cursor-pointer">
      <div class="relative overflow-hidden bg-bg-subtle" style={{ 'aspect-ratio': posterRatio() }}>
        <img
          src={props.event.image}
          alt={props.event.title}
          class="w-full h-full object-cover transition-transform duration-300 group-hover:scale-105"
          loading="lazy"
          onError={handleImageError}
        />

        <button
          type="button"
          onClick={toggleLike}
          class="absolute top-3 left-3 w-9 h-9 bg-bg-card/90 backdrop-blur-sm rounded-full flex items-center justify-center opacity-0 group-hover:opacity-100 hover:bg-bg-card hover:scale-110 transition-all duration-200 focus-visible:opacity-100 focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
          aria-label={liked() ? 'Unlike' : 'Like'}
        >
          <svg
            class={`w-5 h-5 transition-colors ${liked() ? 'fill-red-500 stroke-red-500' : 'fill-none stroke-text-muted'}`}
            viewBox="0 0 24 24"
            stroke-width="2"
          >
            <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z" />
          </svg>
        </button>

        <div class="absolute top-3 right-3 bg-bg-card px-3 py-2 rounded-[--radius-sm] text-center shadow-[--shadow-soft] border border-border-subtle">
          <span class="block text-[10px] font-bold uppercase text-accent tracking-wide">
            {props.event.month}
          </span>
          <span class="block text-xl font-bold leading-none text-text">
            {props.event.day}
          </span>
        </div>

        <span class="absolute bottom-3 left-3 bg-accent-soft text-accent px-2 py-1 rounded-[--radius-sm] text-[10px] font-bold uppercase tracking-widest border border-accent/20">
          {props.event.type}
        </span>
      </div>

      <div class="p-4">
        <h3 class="font-semibold text-sm leading-snug mb-1 line-clamp-2 text-text">
          {props.event.title}
        </h3>
        <p class="text-xs text-text-muted">
          {props.event.venue} · {props.event.city}
        </p>
      </div>
    </article>
  );
}
