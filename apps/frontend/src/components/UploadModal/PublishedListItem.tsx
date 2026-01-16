import { Show, createMemo, createSignal } from 'solid-js';
import type { UserPoster } from '@/lib/api/events';
import { ConfirmDialog } from '@/components/ui';
import { formatShortDate } from '@/utils/date';
import { buildPosterGridSources } from '@/utils/imageSources';

interface PublishedListItemProps {
  poster: UserPoster;
  onDelete: () => Promise<void>;
  onSelect: () => void;
}

function PublishedListItem(props: PublishedListItemProps) {
  const [showDeleteConfirm, setShowDeleteConfirm] = createSignal(false);
  const [deleting, setDeleting] = createSignal(false);
  const posterSources = createMemo(() =>
    props.poster.poster_url ? buildPosterGridSources(props.poster.poster_url) : null
  );

  const handleClick = () => {
    props.onSelect();
  };

  const handleDeleteClick = (event: MouseEvent) => {
    event.stopPropagation();
    setShowDeleteConfirm(true);
  };

  const handleConfirmDelete = async () => {
    setDeleting(true);
    try {
      await props.onDelete();
      setShowDeleteConfirm(false);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <>
      <div
        role="button"
        tabIndex={0}
        onClick={handleClick}
        onKeyDown={(event) => event.key === 'Enter' && handleClick()}
        class="w-full flex items-center gap-3 p-3 text-left transition-all border-l-2 border-transparent hover:bg-bg-tertiary hover:border-fg-tertiary cursor-pointer"
      >
        <div class="w-10 h-14 bg-bg-tertiary border border-border flex-shrink-0 overflow-hidden">
          <Show
            when={posterSources()}
            fallback={
              <div class="w-full h-full flex items-center justify-center">
                <svg class="size-4 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
                </svg>
              </div>
            }
          >
            {(sources) => (
              <img
                src={sources().src}
                srcSet={sources().srcSet}
                sizes={sources().sizes}
                alt={props.poster.title ?? 'Poster'}
                class="w-full h-full object-cover"
                loading="lazy"
                decoding="async"
              />
            )}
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
                {formatShortDate(props.poster.event_date)}
              </span>
            </Show>
            <Show when={props.poster.venue_name}>
              <span class="font-mono text-xs text-fg-tertiary truncate">
                @ {props.poster.venue_name}
              </span>
            </Show>
          </div>
        </div>

        <div class="flex items-center gap-2 flex-shrink-0">
          <button
            type="button"
            onClick={handleDeleteClick}
            class="p-1.5 text-fg-tertiary hover:text-accent-red transition-colors"
            aria-label="Delete poster"
          >
            <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
            </svg>
          </button>
          <svg class="size-4 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
          </svg>
        </div>
      </div>

      <ConfirmDialog
        open={showDeleteConfirm()}
        onOpenChange={setShowDeleteConfirm}
        title="Delete Poster"
        description={`Are you sure you want to delete "${props.poster.title ?? 'this poster'}"? This action cannot be undone.`}
        confirmText="Delete"
        cancelText="Cancel"
        variant="danger"
        onConfirm={handleConfirmDelete}
        loading={deleting()}
      />
    </>
  );
}

export default PublishedListItem;
