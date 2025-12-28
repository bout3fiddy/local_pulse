import { Show, createSignal, createResource } from 'solid-js';
import type { Draft } from '@lib/api/drafts';
import { getDraftImageUrl } from '@lib/api/drafts';
import { ConfirmDialog } from '@/components/ui';

interface DraftListItemProps {
  draft: Draft;
  isSelected: boolean;
  onClick: () => void;
  onDelete: () => void;
}

function DraftListItem(props: DraftListItemProps) {
  const [showDeleteConfirm, setShowDeleteConfirm] = createSignal(false);
  const [deleting, setDeleting] = createSignal(false);

  const [imageUrl] = createResource(
    () => props.draft.image_storage_path,
    async (path) => {
      if (!path) return null;
      return getDraftImageUrl(path);
    }
  );

  const formatDate = (dateStr: string): string => {
    const date = new Date(dateStr);
    return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  };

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
    if (props.draft.location_hint) {
      return props.draft.location_hint;
    }
    return 'Untitled draft';
  };

  return (
    <>
      <div
        role="button"
        tabIndex={0}
        onClick={props.onClick}
        onKeyDown={(e) => e.key === 'Enter' && props.onClick()}
        class="w-full flex items-center gap-3 p-3 text-left transition-all border-l-2 cursor-pointer"
        classList={{
          'bg-accent-green/10 border-accent-green': props.isSelected,
          'bg-transparent border-transparent hover:bg-bg-tertiary hover:border-fg-tertiary': !props.isSelected,
        }}
      >
        <div class="w-10 h-14 bg-bg-tertiary border border-border flex-shrink-0 overflow-hidden">
          <Show
            when={imageUrl()}
            fallback={
              <div class="w-full h-full flex items-center justify-center">
                <svg class="size-4 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
                </svg>
              </div>
            }
          >
            <img src={imageUrl()!} alt="Draft" class="w-full h-full object-cover" />
          </Show>
        </div>

        <div class="flex-1 min-w-0">
          <p class="font-mono text-sm text-fg-primary truncate">
            {draftTitle()}
          </p>
          <p class="font-mono text-xs text-fg-tertiary">
            {formatDate(props.draft.updated_at)}
          </p>
        </div>

        <button
          type="button"
          onClick={handleDeleteClick}
          class="p-1.5 text-fg-tertiary hover:text-accent-red transition-colors flex-shrink-0"
          aria-label="Delete draft"
        >
          <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
          </svg>
        </button>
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
