import { Show, For, createSignal, createEffect, onCleanup } from 'solid-js';
import type { EventData } from '../data';
import { handleImageError } from '../utils/imageFallback';

interface EventModalProps {
  event: EventData | null;
  onClose: () => void;
}

export default function EventModal(props: EventModalProps) {
  const [isVisible, setIsVisible] = createSignal(false);

  createEffect(() => {
    if (props.event) {
      setIsVisible(true);
      document.body.style.overflow = 'hidden';

      const handleEscape = (e: KeyboardEvent) => {
        if (e.key === 'Escape') props.onClose();
      };
      window.addEventListener('keydown', handleEscape);

      onCleanup(() => {
        window.removeEventListener('keydown', handleEscape);
        document.body.style.overflow = '';
      });
    } else {
      setIsVisible(false);
    }
  });

  const handleBackdropClick = (e: MouseEvent) => {
    if (e.target === e.currentTarget) {
      props.onClose();
    }
  };

  return (
    <Show when={props.event}>
      {(event) => (
        <div
          class={`fixed inset-0 z-50 flex items-center justify-center p-4 transition-all duration-300 ${
            isVisible() ? 'bg-black/80 backdrop-blur-sm' : 'bg-transparent'
          }`}
          onClick={handleBackdropClick}
        >
          <article
            class={`relative w-full max-w-3xl max-h-[90vh] overflow-y-auto bg-bg-card rounded-[--radius-md] border border-border shadow-2xl transition-all duration-300 ${
              isVisible() ? 'scale-100 opacity-100' : 'scale-95 opacity-0'
            }`}
          >
            <button
              type="button"
              onClick={props.onClose}
              class="absolute top-4 right-4 z-10 w-10 h-10 bg-bg/80 backdrop-blur-sm rounded-full flex items-center justify-center text-text-muted hover:text-text hover:bg-bg transition-all duration-200 border border-border"
              aria-label="Close"
            >
              <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>

            <div class="relative aspect-[16/9] overflow-hidden">
              <img
                src={event().image}
                alt={event().title}
                class="w-full h-full object-cover"
                onError={handleImageError}
                loading="lazy"
              />
              <div class="absolute inset-0 bg-bg-card/40" />

              <div class="absolute top-4 left-4 bg-accent text-white px-4 py-2 rounded-[--radius-sm] text-center shadow-lg">
                <span class="block text-xs font-bold uppercase tracking-wide">
                  {event().month}
                </span>
                <span class="block text-2xl font-bold leading-none">
                  {event().day}
                </span>
              </div>

              <span class="absolute bottom-4 left-4 bg-accent-soft text-accent px-3 py-1.5 rounded-[--radius-sm] text-xs font-bold uppercase tracking-widest border border-accent/20">
                {event().type}
              </span>
            </div>

            <div class="p-6 md:p-8">
              <h2 class="font-display text-2xl md:text-3xl font-bold text-text-light mb-2 leading-tight">
                {event().title}
              </h2>
              <p class="font-body text-text-muted text-sm mb-6">
                {event().venue} · {event().city}
              </p>

              <Show when={event().description}>
                <div class="mb-6">
                  <p class="font-body text-text leading-relaxed">
                    {event().description}
                  </p>
                </div>
              </Show>

              <div class="grid grid-cols-2 md:grid-cols-3 gap-4 mb-6 p-4 bg-bg-subtle rounded-[--radius-md] border border-border-subtle">
                <div>
                  <p class="text-xs uppercase tracking-widest text-text-muted mb-1">Date</p>
                  <p class="font-mono text-sm text-text">{event().date}</p>
                </div>
                <div>
                  <p class="text-xs uppercase tracking-widest text-text-muted mb-1">Venue</p>
                  <p class="font-mono text-sm text-text">{event().venue}</p>
                </div>
                <div>
                  <p class="text-xs uppercase tracking-widest text-text-muted mb-1">City</p>
                  <p class="font-mono text-sm text-text">{event().city}</p>
                </div>
                <div>
                  <p class="text-xs uppercase tracking-widest text-text-muted mb-1">Genre</p>
                  <p class="font-mono text-sm text-text">{event().type}</p>
                </div>
                <Show when={event().time}>
                  <div>
                    <p class="text-xs uppercase tracking-widest text-text-muted mb-1">Time</p>
                    <p class="font-mono text-sm text-text">{event().time}</p>
                  </div>
                </Show>
                <Show when={event().price}>
                  <div>
                    <p class="text-xs uppercase tracking-widest text-text-muted mb-1">Price</p>
                    <p class="font-mono text-sm text-text">{event().price}</p>
                  </div>
                </Show>
              </div>

              <Show when={event().address}>
                <div class="mb-6 p-3 bg-bg-subtle rounded-[--radius-md] border border-border-subtle flex items-start gap-3">
                  <svg class="w-5 h-5 text-accent mt-0.5 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z" />
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 11a3 3 0 11-6 0 3 3 0 016 0z" />
                  </svg>
                  <div>
                    <p class="text-xs uppercase tracking-widest text-text-muted mb-1">Location</p>
                    <p class="font-mono text-sm text-text">{event().address}</p>
                  </div>
                </div>
              </Show>

              <Show when={event().performers && event().performers!.length > 0}>
                <div class="mb-6">
                  <p class="text-xs uppercase tracking-widest text-text-muted mb-3">Lineup</p>
                  <div class="flex flex-wrap gap-2">
                    <For each={event().performers}>
                      {(performer) => (
                        <span class="bg-accent-soft text-accent px-3 py-1.5 rounded-[--radius-sm] text-sm font-medium border border-accent/20">
                          {performer}
                        </span>
                      )}
                    </For>
                  </div>
                </div>
              </Show>

              <div class="flex flex-col sm:flex-row gap-3">
                <button
                  type="button"
                  class="flex-1 bg-accent text-white px-6 py-3 rounded-[--radius-md] font-semibold hover:bg-accent-hover transition-colors duration-200 text-sm tracking-wide"
                >
                  Get Tickets
                </button>
                <button
                  type="button"
                  class="flex-1 bg-transparent text-text border border-border px-6 py-3 rounded-[--radius-md] font-semibold hover:bg-bg-subtle transition-colors duration-200 text-sm tracking-wide"
                >
                  Share Event
                </button>
              </div>
            </div>
          </article>
        </div>
      )}
    </Show>
  );
}
