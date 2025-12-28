import { Show } from 'solid-js';
import type { UserPoster } from '@lib/api/events';

interface PublishedListItemProps {
  poster: UserPoster;
}

function PublishedListItem(props: PublishedListItemProps) {
  const formatDate = (dateStr: string | null): string => {
    if (!dateStr) return '';
    const date = new Date(dateStr);
    return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  };

  const handleClick = () => {
    window.location.href = `/event/${props.poster.poster_id}`;
  };

  return (
    <button
      type="button"
      onClick={handleClick}
      class="w-full flex items-center gap-3 p-3 text-left transition-all border-l-2 border-transparent hover:bg-bg-tertiary hover:border-fg-tertiary"
    >
      <div class="w-10 h-14 bg-bg-tertiary border border-border flex-shrink-0 overflow-hidden">
        <Show
          when={props.poster.poster_url}
          fallback={
            <div class="w-full h-full flex items-center justify-center">
              <svg class="size-4 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
              </svg>
            </div>
          }
        >
          <img src={props.poster.poster_url} alt={props.poster.title ?? 'Poster'} class="w-full h-full object-cover" />
        </Show>
      </div>

      <div class="flex-1 min-w-0">
        <p class="font-mono text-sm text-fg-primary truncate">
          <Show when={props.poster.title} fallback="Untitled">
            {props.poster.title}
          </Show>
        </p>
        <div class="flex items-center gap-2">
          <Show when={props.poster.event_date}>
            <span class="font-mono text-xs text-fg-tertiary">
              {formatDate(props.poster.event_date)}
            </span>
          </Show>
          <Show when={props.poster.venue_name}>
            <span class="font-mono text-xs text-fg-tertiary truncate">
              @ {props.poster.venue_name}
            </span>
          </Show>
        </div>
      </div>

      <svg class="size-4 text-fg-tertiary flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
      </svg>
    </button>
  );
}

export default PublishedListItem;
