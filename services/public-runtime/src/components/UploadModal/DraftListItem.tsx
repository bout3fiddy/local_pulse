import { Show, createSignal, createResource, createMemo } from 'solid-js';
import type { Draft, DraftMedia } from '@/lib/api/drafts';
import { fetchDraftMedia, getDraftImageUrl } from '@/lib/api/drafts';
import { Button, ConfirmDialog } from '@/components/ui';
import { formatShortDate } from '@/utils/date';

interface DraftListItemProps {
  draft: Draft;
  isSelected: boolean;
  onClick: () => void;
  onDelete: () => void;
  onRetry?: () => void;
}

const UNTITLED_DRAFT_TITLE = 'Untitled draft';
const METADATA_EVENT_TITLE_KEYS = ['event_title', 'eventTitle', 'title'] as const;
const METADATA_POSTER_URL_KEYS = ['poster_url', 'posterUrl'] as const;

function readMetadataString(metadata: Draft['metadata'], keys: readonly string[]): string | null {
  if (!metadata) return null;
  for (const key of keys) {
    const value = metadata[key];
    if (typeof value !== 'string') continue;
    const trimmed = value.trim();
    if (trimmed.length > 0) return trimmed;
  }
  return null;
}

function resolveDraftTitle(draft: Draft): string {
  const metadataTitle = readMetadataString(draft.metadata, METADATA_EVENT_TITLE_KEYS);
  if (metadataTitle) {
    return metadataTitle;
  }
  const locationHint = draft.location_hint?.trim();
  if (locationHint) {
    return locationHint;
  }
  return UNTITLED_DRAFT_TITLE;
}

function resolveMetadataPosterUrl(draft: Draft): string | null {
  return readMetadataString(draft.metadata, METADATA_POSTER_URL_KEYS);
}

function DraftListItem(props: DraftListItemProps) {
  const [showDeleteConfirm, setShowDeleteConfirm] = createSignal(false);
  const [deleting, setDeleting] = createSignal(false);
  const metadataPosterUrl = createMemo(() => resolveMetadataPosterUrl(props.draft));

  const draftKey = createMemo(() => {
    if (!props.draft.id) return null;
    return `${props.draft.id}:${props.draft.updated_at ?? ''}:${props.draft.image_storage_path ?? ''}:${metadataPosterUrl() ?? ''}`;
  });

  const [preview] = createResource(
    draftKey,
    async () => {
      const draftId = props.draft.id;
      if (!draftId) return null;

      const selectPreview = (items: DraftMedia[]) => {
        if (!items.length) return null;
        const sorted = [...items].sort((a, b) => {
          if (a.is_primary !== b.is_primary) {
            return a.is_primary ? -1 : 1;
          }
          return (a.sort_order ?? 0) - (b.sort_order ?? 0);
        });
        const primary = sorted[0];
        if (!primary) return null;
        const url = primary.preview_url || primary.media_url;
        if (!url) return null;
        const previewIsImage = primary.media_type === 'image' || Boolean(primary.preview_url);
        return { url, mediaType: primary.media_type, previewIsImage };
      };

      try {
        const media = await fetchDraftMedia(draftId);
        const selected = selectPreview(media);
        if (selected) {
          return selected;
        }
      } catch {
        // Ignore media fetch errors and fall back to legacy image path.
      }

      if (props.draft.image_storage_path) {
        try {
          const url = await getDraftImageUrl(draftId);
          if (url) {
            return { url, mediaType: 'image', previewIsImage: true };
          }
        } catch {
          // Ignore image fetch errors and fall back to metadata poster URL.
        }
      }

      const fallbackPosterUrl = metadataPosterUrl();
      if (fallbackPosterUrl) {
        return { url: fallbackPosterUrl, mediaType: 'image', previewIsImage: true };
      }

      return null;
    },
    { initialValue: null }
  );
  const previewValue = () => preview.latest ?? null;

  const handleDeleteClick = (e: MouseEvent) => {
    e.stopPropagation();
    setShowDeleteConfirm(true);
  };

  const handleConfirmDelete = async () => {
    setDeleting(true);
    try {
      props.onDelete();
      setShowDeleteConfirm(false);
    } finally {
      setDeleting(false);
    }
  };

  const draftTitle = () => {
    return resolveDraftTitle(props.draft);
  };

  const status = createMemo(() => props.draft.status ?? null);
  const isReady = () => status() === 'ready';
  const isFailed = () => status() === 'failed';
  const isProcessing = () => status() === 'processing';

  return (
    <>
      <div
        role="button"
        tabIndex={0}
        onClick={props.onClick}
        onKeyDown={(e) => e.key === 'Enter' && props.onClick()}
        class="w-full flex items-start gap-3 p-3 text-left transition-all border-l-2 cursor-pointer"
        classList={{
          'bg-accent-green/15 border-accent-green': isReady(),
          'bg-accent-green/20 border-accent-green': props.isSelected && isReady(),
          'bg-accent-red/10 border-accent-red': props.isSelected && isFailed(),
          'bg-bg-tertiary border-fg-tertiary': props.isSelected && isProcessing(),
          'bg-transparent border-transparent hover:bg-bg-tertiary hover:border-fg-tertiary':
            !props.isSelected,
          'ring-1 ring-inset ring-accent-green/30': isReady() && !props.isSelected,
          'ring-1 ring-inset ring-accent-red/25': isFailed() && !props.isSelected,
          'ring-1 ring-inset ring-border': isProcessing() && !props.isSelected,
        }}
      >
        <div
          class="w-10 h-14 bg-bg-tertiary border flex-shrink-0 overflow-hidden relative"
          classList={{
            'border-accent-green/50': isReady(),
            'border-accent-red/50': isFailed(),
            'border-border': !isReady() && !isFailed(),
          }}
        >
          <Show
            when={previewValue()}
            fallback={
              <div class="w-full h-full flex items-center justify-center">
                <svg
                  class="size-4 text-fg-tertiary"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z"
                  />
                </svg>
              </div>
            }
          >
            <Show
              when={previewValue()?.previewIsImage}
              fallback={
                <video
                  src={previewValue()?.url}
                  class="w-full h-full object-cover"
                  muted
                  playsinline
                  preload="metadata"
                />
              }
            >
              <img src={previewValue()!.url} alt="Draft" class="w-full h-full object-cover" />
            </Show>
          </Show>
        </div>

        <div class="flex-1 min-w-0 flex flex-col gap-1">
          <p class="font-mono text-sm text-fg-primary truncate">{draftTitle()}</p>
          <p class="font-mono text-xs text-fg-tertiary">
            {formatShortDate(props.draft.updated_at)}
          </p>
          <Show when={status() === 'processing' || status() === 'failed'}>
            <p
              class="font-mono text-xs"
              classList={{
                'text-fg-tertiary': status() === 'processing',
                'text-accent-blue': status() === 'failed',
              }}
            >
              {status() === 'processing' && 'Processing…'}
              {status() === 'failed' && 'Needs retry'}
            </p>
          </Show>
        </div>

        <button
          type="button"
          onClick={handleDeleteClick}
          class="p-1.5 text-fg-tertiary hover:text-accent-red transition-colors flex-shrink-0"
          aria-label="Delete draft"
        >
          <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
            />
          </svg>
        </button>
        <Show when={isFailed() && props.onRetry}>
          <Button
            variant="warning"
            size="sm"
            onClick={(e) => {
              e.stopPropagation();
              props.onRetry?.();
            }}
          >
            Retry
          </Button>
        </Show>
      </div>

      <ConfirmDialog
        open={showDeleteConfirm()}
        onOpenChange={setShowDeleteConfirm}
        title="Delete Draft"
        description={`Are you sure you want to delete "${draftTitle()}"? This action cannot be undone.`}
        confirmText="Delete"
        cancelText="Cancel"
        variant="danger"
        onConfirm={handleConfirmDelete}
        loading={deleting()}
      />
    </>
  );
}

export default DraftListItem;
