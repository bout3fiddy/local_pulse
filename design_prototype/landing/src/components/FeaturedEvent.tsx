import { For, Show } from 'solid-js';
import type { EventData } from '../data';
import { handleImageError } from '../utils/imageFallback';

interface FeaturedEventProps {
  event: EventData;
  onClick?: (event: EventData) => void;
}

export default function FeaturedEvent(props: FeaturedEventProps) {
  const handleClick = () => {
    props.onClick?.(props.event);
  };

  return (
    <div>
      <div class="flex items-center gap-3 mb-6">
        <span class="w-8 h-0.5 bg-accent"></span>
        <h2 class="text-sm font-bold uppercase tracking-widest text-accent">
          Featured Event
        </h2>
      </div>

      <article
        class="bg-bg-featured rounded-[--radius-lg] overflow-hidden shadow-[--shadow-hover] border border-border-subtle cursor-pointer hover:shadow-[--shadow-glow] transition-shadow"
        onClick={handleClick}
      >
        <div class="grid grid-cols-1 md:grid-cols-[1fr_1.2fr]">
          <div class="relative aspect-[4/3] md:aspect-auto overflow-hidden">
            <img
              src={props.event.image}
              alt={props.event.title}
              class="w-full h-full object-cover"
              onError={handleImageError}
              loading="lazy"
            />
            <div class="absolute inset-0 bg-bg-featured/30 hidden md:block" />
            <div class="absolute inset-0 bg-bg-featured/40 md:hidden" />

            <div class="absolute top-4 left-4 bg-accent text-white px-3 py-2 rounded-[--radius-sm] text-center shadow-[--shadow-glow]">
              <span class="block text-[10px] font-bold uppercase tracking-wide">
                {props.event.month}
              </span>
              <span class="block text-2xl font-bold leading-none">
                {props.event.day}
              </span>
            </div>

            <span class="absolute top-4 right-4 bg-white/10 backdrop-blur-sm text-white px-3 py-1 rounded-[--radius-sm] text-xs font-semibold uppercase tracking-wide border border-white/20">
              {props.event.type}
            </span>
          </div>

          <div class="p-6 md:p-8 lg:p-10 text-text-light flex flex-col h-full min-h-[280px]">
            <div class="flex-1">
              <h3 class="font-bold text-2xl md:text-3xl mb-3 leading-tight line-clamp-2">
                {props.event.title}
              </h3>

              <p class="text-text-muted text-sm mb-4 line-clamp-1">
                {props.event.venue} · {props.event.city}
              </p>

              <p class="text-text text-sm leading-relaxed hidden md:block line-clamp-2">
                An unmissable night of cutting-edge electronic music featuring top-tier artists and an immersive audiovisual experience.
              </p>
            </div>

            <Show when={props.event.performers && props.event.performers.length > 0}>
              <div class="my-6">
                <p class="text-xs uppercase tracking-widest text-text-muted mb-3">Lineup</p>
                <div class="flex flex-wrap gap-2 max-h-[72px] overflow-hidden">
                  <For each={props.event.performers?.slice(0, 6)}>
                    {(performer) => (
                      <span class="bg-accent-soft text-accent px-3 py-1.5 rounded-[--radius-sm] text-xs font-medium whitespace-nowrap truncate max-w-[140px]">
                        {performer}
                      </span>
                    )}
                  </For>
                </div>
              </div>
            </Show>

            <button
              type="button"
              class="w-full md:w-auto md:self-start bg-accent text-white px-8 py-3 rounded-[--radius-sm] font-semibold hover:bg-accent-hover hover:shadow-[--shadow-glow] transition-all duration-200 active:translate-y-0.5 mt-auto flex-shrink-0"
            >
              Get Tickets
            </button>
          </div>
        </div>
      </article>
    </div>
  );
}
