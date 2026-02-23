import { batch, createSignal } from 'solid-js';
import type { EventSummary } from '@/types/event';
import { createEventSlug, closeEventHash, openEventHash } from '@/utils/event';

export function useUploadPreviewState() {
  const [previewEvent, setPreviewEvent] = createSignal<EventSummary | null>(null);
  const [previewDraftId, setPreviewDraftId] = createSignal<string | null>(null);

  const openPreview = (event: EventSummary, draftId?: string | null) => {
    batch(() => {
      setPreviewEvent(event);
      setPreviewDraftId(draftId ?? null);
    });
    openEventHash(createEventSlug(event), event);
  };

  const closePreview = () => {
    batch(() => {
      setPreviewEvent(null);
      setPreviewDraftId(null);
    });
    closeEventHash();
  };

  const resetPreview = () => {
    batch(() => {
      setPreviewEvent(null);
      setPreviewDraftId(null);
    });
  };

  return {
    previewEvent,
    previewDraftId,
    setPreviewEvent,
    setPreviewDraftId,
    openPreview,
    closePreview,
    resetPreview,
  };
}
