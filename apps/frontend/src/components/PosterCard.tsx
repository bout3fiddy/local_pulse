import { Show, createMemo } from 'solid-js';
import type { EventSummary } from '@/types/event';
import { createEventSlug, getEventAccentColor, formatEventType } from '@/utils/event';
import { isActivationKey, isInteractiveElement } from '@/utils/keyboard';
import { formatPriceSummary } from '@/utils/pricing';
import { getPosterCardViewTransitionName } from '@/utils/viewTransitions';
import PosterImage from '@/components/PosterImage';

interface PosterCardProps {
  event: EventSummary;
  onClick?: (event: EventSummary) => void;
  onHover?: (event: EventSummary) => void;
  suppressViewTransition?: boolean;
}

function getFirstGenre(event: EventSummary): string | null {
  const genres = event.genres;
  if (genres && genres.length > 0) return genres[0];
  return null;
}

function PosterCard(props: PosterCardProps) {
  const accentColor = createMemo(() => getEventAccentColor(props.event));
  const venueName = createMemo(() => props.event.venue_name?.trim() || null);
  const venueCity = createMemo(() => props.event.venue_city?.trim() || null);
  const eventSlug = createMemo(() => createEventSlug(props.event));
  const eventTypeLabel = createMemo(() => formatEventType(props.event.event_type));
  const genreTag = createMemo(() => getFirstGenre(props.event));
  const priceDisplay = createMemo(() => formatPriceSummary(props.event.pricing));

  const handleCardClick = () => {
    props.onClick?.(props.event);
  };

  const handlePrefetch = () => {
    props.onHover?.(props.event);
  };

  const handleKeyDown = (e: KeyboardEvent) => {
    if (!isActivationKey(e)) return;
    if (isInteractiveElement(e.target as HTMLElement | null)) return;
    e.preventDefault();
    props.onClick?.(props.event);
  };

  return (
    <article
      class="poster-card"
      style={{
        '--accent-color': accentColor(),
        ...(props.suppressViewTransition
          ? {}
          : {
              'view-transition-name': getPosterCardViewTransitionName(props.event.poster_id, 'grid'),
              'view-transition-class': 'event-card',
            }),
      }}
      onClick={handleCardClick}
      onKeyDown={handleKeyDown}
      onPointerEnter={handlePrefetch}
      onFocus={handlePrefetch}
      tabIndex={0}
      role="button"
      aria-label={`${props.event.title} details`}
      aria-haspopup="dialog"
      data-poster-id={props.event.poster_id}
      data-slug={eventSlug()}
    >
      <PosterImage
        event={props.event}
        dateBadgeSize="sm"
        showLikeButton
        showCityBadge={false}
      />

      <div class="poster-card-footer">
        <Show when={eventTypeLabel() || genreTag()}>
          <div class="poster-card-tags">
            <Show when={eventTypeLabel()}>
              <span class="poster-card-type-tag">{eventTypeLabel()}</span>
            </Show>
            <Show when={genreTag()}>
              <span class="poster-card-genre-tag">{genreTag()}</span>
            </Show>
          </div>
        </Show>
        <h3 class="poster-card-title">{props.event.title}</h3>
        <Show when={venueName() || venueCity()}>
          <p class="poster-card-location">
            <Show when={venueName()}>
              <span>{venueName()}</span>
              <Show when={venueCity()}>, </Show>
            </Show>
            <Show when={venueCity()}>
              <span class="poster-card-city">{venueCity()}</span>
            </Show>
          </p>
        </Show>
        <Show when={priceDisplay()}>
          <span class="poster-card-price">{priceDisplay()}</span>
        </Show>
      </div>
    </article>
  );
}

export default PosterCard;
