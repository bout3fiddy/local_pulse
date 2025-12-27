import { Show, createSignal, createMemo } from 'solid-js';
import type { EventSummary } from '@/types/event';

interface PosterCardProps {
  event: EventSummary;
  onClick?: (event: EventSummary) => void;
}

const ACCENT_PALETTE = [
  'var(--color-accent-cyan)',
  'var(--color-palette-teal)',
  'var(--color-palette-green)',
  'var(--color-palette-amber)',
  'var(--color-palette-orange)',
  'var(--color-palette-rose)',
  'var(--color-palette-pink)',
  'var(--color-palette-sky)',
  'var(--color-palette-lime)',
  'var(--color-palette-violet)',
  'var(--color-palette-indigo)',
  'var(--color-palette-emerald)',
  'var(--color-palette-fuchsia)',
  'var(--color-palette-blue)',
] as const;

function getAccentColor(eventType: string | null): string {
  if (!eventType) return 'var(--color-accent-cyan)';
  
  const normalized = eventType.toLowerCase().trim();
  const hash = normalized.split('').reduce(
    (acc, char) => ((acc << 5) - acc + char.charCodeAt(0)) | 0,
    0
  );
  const index = Math.abs(hash) % ACCENT_PALETTE.length;
  return ACCENT_PALETTE[index];
}

function formatSingleDate(isoString: string): { month: string; day: number } {
  const date = new Date(isoString);
  const month = date.toLocaleDateString('en-US', { month: 'short' }).toUpperCase();
  const day = date.getDate();
  return { month, day };
}

interface DateBadgeData {
  isTba: boolean;
  isMultiDate: boolean;
  dates: Array<{ day: number; month: string }>;
}

function getDateBadgeData(
  datetime: string | null,
  datetimes: string[] | null
): DateBadgeData {
  if (datetimes && datetimes.length > 1) {
    const first = formatSingleDate(datetimes[0]);
    const last = formatSingleDate(datetimes[datetimes.length - 1]);
    return {
      isTba: false,
      isMultiDate: true,
      dates: [first, last],
    };
  }

  if (datetime) {
    const { month, day } = formatSingleDate(datetime);
    return {
      isTba: false,
      isMultiDate: false,
      dates: [{ day, month }],
    };
  }

  return {
    isTba: true,
    isMultiDate: false,
    dates: [],
  };
}

function getEventType(event: EventSummary): string | null {
  return event.vision_context?.event_type || event.overall_theme || null;
}

function PosterCard(props: PosterCardProps) {
  const [imageLoaded, setImageLoaded] = createSignal(false);
  const [imageError, setImageError] = createSignal(false);
  const [isLiked, setIsLiked] = createSignal(false);
  
  const eventType = createMemo(() => getEventType(props.event));
  const accentColor = createMemo(() => getAccentColor(eventType()));
  
  const dateBadge = createMemo(() => 
    getDateBadgeData(props.event.event_datetime, props.event.event_datetimes)
  );
  
  const displayLocation = createMemo(() => {
    if (props.event.venue_city) return props.event.venue_city.toUpperCase();
    if (props.event.venue_name) return props.event.venue_name.toUpperCase();
    if (props.event.location) {
      const parts = props.event.location.split(',');
      const city = parts.length > 1 ? parts[parts.length - 1].trim() : parts[0].trim();
      return city.toUpperCase();
    }
    return null;
  });

  const handleLikeClick = (e: MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsLiked(!isLiked());
  };

  const handleCardClick = (e: MouseEvent) => {
    if ((e.target as HTMLElement).closest('.like-button')) {
      return;
    }
    props.onClick?.(props.event);
  };

  return (
    <div
      class="block relative overflow-hidden cursor-pointer group"
      onClick={handleCardClick}
      data-poster-id={props.event.poster_id}
    >
      <article 
        class="poster-card"
        style={{ '--accent-color': accentColor() }}
      >
        <div class="poster-image-container">
          <Show when={!imageError()}>
            <img
              src={props.event.poster_url}
              alt={props.event.title}
              loading="lazy"
              decoding="async"
              onLoad={() => setImageLoaded(true)}
              onError={() => setImageError(true)}
              class={`poster-card-img ${imageLoaded() ? 'opacity-100' : 'opacity-0'}`}
            />
          </Show>
          
          <Show when={!imageLoaded() && !imageError()}>
            <div class="poster-loading" />
          </Show>
          
          <Show when={imageError()}>
            <div class="absolute inset-0 flex flex-col items-center justify-center gap-2 text-fg-tertiary">
              <svg class="w-12 h-12" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
              </svg>
              <span class="text-xs">Image unavailable</span>
            </div>
          </Show>
          
          {/* Date Badge */}
          <Show
            when={!dateBadge().isTba}
            fallback={
              <div class="date-badge date-badge-tba">
                <span class="font-mono text-sm font-bold text-fg-tertiary">TBA</span>
              </div>
            }
          >
            <div class={`date-badge ${dateBadge().isMultiDate ? 'has-multiple-dates' : ''}`}>
              <Show when={dateBadge().isMultiDate} fallback={
                <div class="flex flex-col items-center">
                  <span class="date-badge-day">{dateBadge().dates[0].day}</span>
                  <span class="date-badge-month">{dateBadge().dates[0].month}</span>
                </div>
              }>
                <div class="flex flex-col items-center">
                  <span class="date-badge-day">{dateBadge().dates[0].day}</span>
                  <span class="date-badge-month">{dateBadge().dates[0].month}</span>
                </div>
                <span class="date-badge-separator">–</span>
                <div class="flex flex-col items-center">
                  <span class="date-badge-day">{dateBadge().dates[1].day}</span>
                  <span class="date-badge-month">{dateBadge().dates[1].month}</span>
                </div>
              </Show>
            </div>
          </Show>
          
          {/* Venue Badge */}
          <Show when={displayLocation()}>
            <div class="venue-badge">
              <span class="venue-badge-city">{displayLocation()}</span>
            </div>
          </Show>
          
          {/* Like Button */}
          <button
            type="button"
            class={`like-button ${isLiked() ? 'liked' : ''}`}
            onClick={handleLikeClick}
            aria-label={isLiked() ? 'Unlike event' : 'Like event'}
          >
            <span class="pixel-heart" />
          </button>
          
          {/* Event Type Badge */}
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
      </article>
    </div>
  );
}

export default PosterCard;
