import { Show, createMemo } from 'solid-js';
import type { EventSummary } from '@/types/event';
import { createEventSlug, getEventAccentColor, getEventLocationLine } from '@/utils/event';
import { isActivationKey, isInteractiveElement } from '@/utils/keyboard';
import PosterImage from '@/components/PosterImage';

interface PosterCardProps {
  event: EventSummary;
  onClick?: (event: EventSummary) => void;
}

function PosterCard(props: PosterCardProps) {
  const accentColor = createMemo(() => getEventAccentColor(props.event));
  const locationLine = createMemo(() => getEventLocationLine(props.event));
  const eventSlug = createMemo(() => createEventSlug(props.event));

  const handleCardClick = (e: MouseEvent) => {
    if ((e.target as HTMLElement).closest('.like-button')) {
      return;
    }
    props.onClick?.(props.event);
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
      style={{ '--accent-color': accentColor() }}
      onClick={handleCardClick}
      onKeyDown={handleKeyDown}
      tabIndex={0}
      role="button"
      aria-label={`${props.event.title} details`}
      aria-haspopup="dialog"
      data-poster-id={props.event.poster_id}
      data-slug={eventSlug()}
    >
      <PosterImage event={props.event} />

      <div class="poster-card-footer">
        <h3 class="poster-card-title">{props.event.title}</h3>
        <Show when={locationLine()}>
          <p class="poster-card-location">{locationLine()}</p>
        </Show>
      </div>
    </article>
  );
}

export default PosterCard;
