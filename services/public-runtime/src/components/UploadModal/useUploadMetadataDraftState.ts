import { createEffect, createMemo, createSignal, onCleanup, on } from 'solid-js';
import type { Accessor } from 'solid-js';
import { createDraft, updateDraft } from '@/lib/api/drafts';
import { handleAuthError } from '@/lib/api/authErrors';
import { showErrorWithFallback } from '@/lib/toast/showErrorWithFallback';
import { showError } from '@/lib/toast/runtime';
import { buildDraftPayload } from './draftHelpers';
import type { UploadMediaItem, UploadState } from './types';

const AUTOSAVE_DELAY_MS = 1500;

const buildMediaSignature = (item: UploadMediaItem) => ({
  id: item.id,
  draftMediaId: item.draftMediaId,
  storagePath: item.storagePath,
  mediaType: item.mediaType,
  sortOrder: item.sortOrder,
  isPrimary: item.isPrimary,
  fileKey: item.file ? `${item.file.name}:${item.file.size}:${item.file.lastModified}` : null,
});

const buildDraftSignature = (state: UploadState) =>
  JSON.stringify({
    urls: state.urls,
    ticketUrl: state.ticketUrl.trim(),
    locationHint: state.locationHint.trim(),
    extraContext: state.extraContext.trim(),
    imageStoragePath: state.imageStoragePath,
    media: state.media.map(buildMediaSignature),
  });

const hasDraftContent = (state: UploadState) =>
  state.media.length > 0 ||
  state.urls.length > 0 ||
  state.ticketUrl.trim().length > 0 ||
  state.locationHint.trim().length > 0 ||
  state.extraContext.trim().length > 0;

interface UseUploadMetadataDraftStateOptions {
  state: Accessor<UploadState>;
  draftId: Accessor<string | null>;
  onUpdate: (updates: Partial<UploadState>) => void;
  onDraftSaved: () => void;
  onPersistMedia: (draftId: string) => Promise<void>;
}

export function useUploadMetadataDraftState(options: UseUploadMetadataDraftStateOptions): {
  saving: Accessor<boolean>;
  hasDraftChanges: Accessor<boolean>;
  hasLastSaved: Accessor<boolean>;
  canSave: Accessor<boolean>;
  saveDraft: (saveOptions?: { refetch?: boolean }) => Promise<void>;
  formatLastSaved: () => string;
} {
  const [saving, setSaving] = createSignal(false);
  const [authBlocked, setAuthBlocked] = createSignal(false);
  const [lastSaved, setLastSaved] = createSignal<Date | null>(null);
  const [lastSavedSignature, setLastSavedSignature] = createSignal<string | null>(null);
  const currentSignature = createMemo(() => buildDraftSignature(options.state()));
  const hasContent = createMemo(() => hasDraftContent(options.state()));
  const hasDraftChanges = createMemo(() => {
    const lastSignature = lastSavedSignature();
    if (!lastSignature) {
      return hasContent();
    }
    return currentSignature() !== lastSignature;
  });

  let previousDraftId: string | null = null;
  let saveTimeout: ReturnType<typeof setTimeout> | undefined;

  const saveDraft = async (saveOptions: { refetch?: boolean } = {}): Promise<void> => {
    if (authBlocked() || saving() || !hasDraftChanges()) return;

    const currentDraftId = options.draftId();
    const isNewDraft = !currentDraftId;
    setSaving(true);

    try {
      let resolvedDraftId = currentDraftId;
      if (!resolvedDraftId) {
        const draftData = buildDraftPayload(options.state(), options.state().imageStoragePath);
        const draft = await createDraft(draftData);
        resolvedDraftId = draft.id;
        options.onUpdate({ draftId: draft.id });
      }

      await options.onPersistMedia(resolvedDraftId);
      const draftData = buildDraftPayload(options.state(), options.state().imageStoragePath);
      await updateDraft(resolvedDraftId, draftData);

      setLastSaved(new Date());
      setLastSavedSignature(currentSignature());
      if (saveOptions.refetch !== false || isNewDraft) {
        options.onDraftSaved();
      }
    } catch (err) {
      if (handleAuthError(err)) {
        setAuthBlocked(true);
        return;
      }
      showErrorWithFallback(err, 'Failed to save draft', showError);
    } finally {
      setSaving(false);
    }
  };

  const canSave = createMemo(() => {
    if (saving() || authBlocked()) return false;
    return hasDraftChanges();
  });

  const scheduleSave = (): void => {
    if (saveTimeout) {
      clearTimeout(saveTimeout);
    }
    saveTimeout = setTimeout(() => {
      void saveDraft({ refetch: false });
    }, AUTOSAVE_DELAY_MS);
  };

  createEffect(() => {
    if (authBlocked() || saving() || !hasDraftChanges() || !hasContent()) return;
    scheduleSave();
  });

  createEffect(
    on(
      () => options.draftId(),
      (draftId) => {
        if (draftId === previousDraftId) return;

        if (!draftId) {
          setLastSaved(null);
          setLastSavedSignature(null);
          previousDraftId = draftId;
          return;
        }

        if (previousDraftId && previousDraftId !== draftId) {
          setLastSaved(null);
        }

        setLastSavedSignature(currentSignature());
        previousDraftId = draftId;
      }
    )
  );

  onCleanup(() => {
    if (saveTimeout) {
      clearTimeout(saveTimeout);
    }
  });

  const formatLastSaved = (): string => {
    const saved = lastSaved();
    if (!saved) return '';
    return saved.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
  };

  return {
    saving,
    hasDraftChanges,
    hasLastSaved: () => !!lastSaved(),
    canSave,
    saveDraft,
    formatLastSaved,
  };
}
