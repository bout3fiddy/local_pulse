import {
  createEffect,
  createMemo,
  createSignal,
  on,
  onCleanup,
} from 'solid-js';
import { createStore } from 'solid-js/store';
import { useNavigate, useParams } from '@solidjs/router';
import { showError, showSuccess } from '@/lib/toast/runtime';
import { showErrorWithFallback } from '@/lib/toast/showErrorWithFallback';
import { useAuth } from '@/stores/auth';
import { ApiError } from '@/lib/api/client';
import {
  createDraft,
  deleteDraftMedia,
  fetchDraft,
  publishDraft,
  syncDraftMedia,
  updateDraft,
  uploadDraftMedia,
} from '@/lib/api/drafts';
import { validateMediaFile, validateMediaSelection } from '@/utils/fileValidation';
import {
  loadDraftMedia,
  buildMediaItem,
  revokeMediaPreview,
  syncMediaState,
} from '@/components/UploadModal/uploadStateUtils';
import type { CropData, UploadMediaItem } from '@/components/UploadModal/types';
import {
  emptyEventDraftData,
  type EventDraftData,
} from '@localpulse/api-contracts';

const AUTOSAVE_DELAY_MS = 1500;

interface MediaState {
  media: UploadMediaItem[];
  primaryMediaId: string | null;
}

export interface FlowState {
  draftId: string | null;
  publishing: boolean;
  publishError: string | null;
  rejection: { field?: string; reason: string; explanation?: string } | null;
}

/**
 * State + autosave + publish hook for the new CreateDraftPage.
 *
 * Replaces ``useUploadFlowState`` from the legacy upload modal world. The
 * publish path no longer involves enrichment polling — we autosave the draft
 * (event_data + media) on every change, and Publish is a single
 * ``POST /api/drafts/{id}/publish`` call.
 */
export function useCreateDraftState() {
  const navigate = useNavigate();
  const params = useParams<{ draftId?: string }>();
  const auth = useAuth();

  const [eventData, setEventData] = createStore<EventDraftData>(emptyEventDraftData());
  const [mediaState, setMediaState] = createSignal<MediaState>({
    media: [],
    primaryMediaId: null,
  });
  const [flowState, setFlowState] = createSignal<FlowState>({
    draftId: params.draftId ?? null,
    publishing: false,
    publishError: null,
    rejection: null,
  });
  const [saving, setSaving] = createSignal(false);
  const [lastSaved, setLastSaved] = createSignal<Date | null>(null);
  const [lastSavedSignature, setLastSavedSignature] = createSignal<string | null>(null);

  const buildSignature = (data: EventDraftData, ms: MediaState): string =>
    JSON.stringify({
      e: data,
      m: ms.media.map((item) => ({
        id: item.id,
        sortOrder: item.sortOrder,
        isPrimary: item.isPrimary,
        draftMediaId: item.draftMediaId ?? null,
      })),
    });

  const currentSignature = createMemo(() =>
    buildSignature(eventData, mediaState()),
  );

  const hasDraftChanges = createMemo(() => {
    const last = lastSavedSignature();
    if (!last) {
      // First save: only mark as dirty when there's actual content.
      return Boolean(
        eventData.title.trim() ||
          eventData.venue_name.trim() ||
          mediaState().media.length > 0,
      );
    }
    return currentSignature() !== last;
  });

  let saveTimer: ReturnType<typeof setTimeout> | undefined;
  let hydrating = false;

  onCleanup(() => {
    if (saveTimer) clearTimeout(saveTimer);
    mediaState().media.forEach(revokeMediaPreview);
  });

  // Hydrate from existing draft on /publish/edit/:draftId
  let hydrated = false;
  createEffect(() => {
    if (!auth.initialized() || !auth.isAuthenticated()) return;
    const draftId = params.draftId;
    if (!draftId || hydrated) return;
    hydrated = true;
    hydrating = true;

    void (async () => {
      try {
        const [draft, media] = await Promise.all([
          fetchDraft(draftId),
          loadDraftMedia(draftId),
        ]);
        const primaryMedia = media.find((m) => m.isPrimary) ?? media[0] ?? null;
        setMediaState({ media, primaryMediaId: primaryMedia?.id ?? null });
        if (draft.event_data) {
          // Deep merge over defaults so missing fields don't crash the form.
          setEventData(() => ({
            ...emptyEventDraftData(),
            ...draft.event_data,
          }));
        }
        setFlowState((prev) => ({ ...prev, draftId }));
        setLastSavedSignature(currentSignature());
      } catch (err) {
        showErrorWithFallback(err, 'Failed to load draft', showError);
      } finally {
        hydrating = false;
      }
    })();
  });

  const persistMedia = async (draftId: string): Promise<void> => {
    const current = mediaState();
    const pendingIndices = current.media
      .map((item, i) => (!item.draftMediaId && item.file ? i : -1))
      .filter((i) => i >= 0);
    if (pendingIndices.length === 0) return;

    const results = await Promise.all(
      pendingIndices.map((i) => {
        const item = current.media[i];
        return uploadDraftMedia(draftId, item.file!, {
          media_type: item.mediaType,
          sort_order: item.sortOrder,
          is_primary: item.isPrimary,
        });
      }),
    );

    const updatedMedia = [...current.media];
    pendingIndices.forEach((i, ri) => {
      updatedMedia[i] = {
        ...updatedMedia[i],
        draftMediaId: results[ri].id,
        storagePath: results[ri].storage_path,
      };
    });
    setMediaState((prev) => ({ ...prev, media: updatedMedia }));

    const syncPayload = updatedMedia
      .filter((item) => item.draftMediaId)
      .map((item) => ({
        id: item.draftMediaId as string,
        sort_order: item.sortOrder,
        is_primary: item.isPrimary,
      }));
    if (syncPayload.length > 0) {
      await syncDraftMedia(draftId, syncPayload);
    }
  };

  const saveDraft = async (saveOptions: { force?: boolean } = {}): Promise<string | null> => {
    if (saving() || hydrating) return flowState().draftId;
    if (!hasDraftChanges() && !saveOptions.force) return flowState().draftId;
    setSaving(true);
    try {
      let draftId = flowState().draftId;
      if (!draftId) {
        const created = await createDraft({ event_data: { ...eventData } });
        draftId = created.id;
        setFlowState((prev) => ({ ...prev, draftId }));
      }
      await persistMedia(draftId);
      await updateDraft(draftId, { event_data: { ...eventData } });
      setLastSaved(new Date());
      setLastSavedSignature(currentSignature());
      return draftId;
    } catch (err) {
      showErrorWithFallback(err, 'Failed to save draft', showError);
      return null;
    } finally {
      setSaving(false);
    }
  };

  const scheduleAutosave = () => {
    if (saveTimer) clearTimeout(saveTimer);
    saveTimer = setTimeout(() => {
      void saveDraft();
    }, AUTOSAVE_DELAY_MS);
  };

  createEffect(
    on(currentSignature, () => {
      if (hydrating) return;
      if (!hasDraftChanges()) return;
      scheduleAutosave();
    }),
  );

  const formatLastSaved = (): string => {
    const saved = lastSaved();
    if (!saved) return '';
    return saved.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
  };

  // ---- Media handlers ----------------------------------------------------

  const handleFilesAdded = (files: File[], cropData?: CropData | null) => {
    const current = mediaState();
    const selectionError = validateMediaSelection(
      files,
      current.media.length,
      current.media.filter((item) => item.mediaType === 'video').length,
    );
    if (selectionError) {
      showError(selectionError);
      return;
    }
    for (const file of files) {
      const fileError = validateMediaFile(file);
      if (fileError) {
        showError(fileError);
        return;
      }
    }
    const newItems = files.map((file, index) => {
      const item = buildMediaItem(file, current.media.length + index);
      // Apply crop data to the first file if provided
      if (index === 0 && cropData) {
        return { ...item, cropData };
      }
      return item;
    });
    const nextMedia = [...current.media, ...newItems];
    const { updatedMedia, nextPrimaryId } = syncMediaState(nextMedia, current.primaryMediaId);
    setMediaState({ media: updatedMedia, primaryMediaId: nextPrimaryId });
  };

  const handleSetPrimary = (mediaId: string) => {
    const current = mediaState();
    const { updatedMedia, nextPrimaryId } = syncMediaState(current.media, mediaId);
    setMediaState({ media: updatedMedia, primaryMediaId: nextPrimaryId });
  };

  const handleRemoveMedia = (mediaId: string) => {
    const current = mediaState();
    const removed = current.media.find((item) => item.id === mediaId);
    if (removed) {
      revokeMediaPreview(removed);
      const draftId = flowState().draftId;
      if (removed.draftMediaId && draftId) {
        void deleteDraftMedia(draftId, removed.draftMediaId).catch(() => {
          showError('Failed to remove draft media');
        });
      }
    }
    const remaining = current.media.filter((item) => item.id !== mediaId);
    const { updatedMedia, nextPrimaryId } = syncMediaState(remaining, current.primaryMediaId);
    setMediaState({ media: updatedMedia, primaryMediaId: nextPrimaryId });
  };

  const handleReplaceMedia = (mediaId: string, file: File) => {
    const error = validateMediaFile(file);
    if (error) {
      showError(error);
      return;
    }
    const current = mediaState();
    const oldItem = current.media.find((item) => item.id === mediaId);
    if (oldItem) revokeMediaPreview(oldItem);
    const newItem = buildMediaItem(file, 0);
    const updatedMedia = current.media.map((item) =>
      item.id === mediaId
        ? { ...newItem, id: mediaId, sortOrder: item.sortOrder, isPrimary: item.isPrimary }
        : item,
    );
    setMediaState({ media: updatedMedia, primaryMediaId: current.primaryMediaId });
  };

  // ---- Form handler ------------------------------------------------------

  const updateEventData = (patch: Partial<EventDraftData>) => {
    setEventData(patch as Partial<EventDraftData>);
  };

  // ---- Validation + Publish ----------------------------------------------

  const canPublish = createMemo(() => {
    if (!eventData.title.trim()) return false;
    if (!eventData.venue_name.trim()) return false;
    if (eventData.event_datetime_ranges.length === 0) return false;
    if (!eventData.event_datetime_ranges[0].start) return false;
    if (mediaState().media.length === 0) return false;
    return true;
  });

  const handlePublish = async () => {
    if (!canPublish()) {
      showError('Fill in title, venue, at least one date, and at least one poster image.');
      return;
    }
    setFlowState((prev) => ({ ...prev, publishing: true, publishError: null, rejection: null }));
    try {
      const draftId = await saveDraft({ force: true });
      if (!draftId) {
        setFlowState((prev) => ({ ...prev, publishing: false }));
        return;
      }
      const result = await publishDraft(draftId);
      showSuccess('Published');
      navigate(result.event_url);
    } catch (err) {
      const apiError = err instanceof ApiError ? err : undefined;
      const detail = (apiError?.body && typeof apiError.body === 'object'
        ? (apiError.body as { detail?: unknown }).detail
        : undefined) as Record<string, unknown> | undefined;
      const errorCode = detail && typeof detail === 'object' ? (detail['error'] as string | undefined) : undefined;
      const detailDetails = detail && typeof detail === 'object' ? (detail['details'] as Record<string, unknown> | undefined) : undefined;
      if (errorCode === 'safety_rejected' && detailDetails) {
        setFlowState((prev) => ({
          ...prev,
          publishing: false,
          rejection: {
            field: typeof detailDetails['field'] === 'string' ? (detailDetails['field'] as string) : undefined,
            reason: String(detailDetails['reason'] ?? 'unsafe'),
            explanation:
              typeof detailDetails['explanation'] === 'string'
                ? (detailDetails['explanation'] as string)
                : undefined,
          },
        }));
        showError(`Rejected: ${detailDetails['reason'] ?? 'unsafe content'}`);
        return;
      }
      if (errorCode === 'duplicate_event' && detailDetails) {
        setFlowState((prev) => ({ ...prev, publishing: false }));
        showError(`Duplicate of an existing event (poster ${detailDetails['poster_id'] ?? 'unknown'}).`);
        return;
      }
      setFlowState((prev) => ({ ...prev, publishing: false, publishError: 'Publish failed' }));
      showErrorWithFallback(err, 'Publish failed', showError);
    }
  };

  const handleCancel = () => {
    mediaState().media.forEach(revokeMediaPreview);
    void navigate('/publish');
  };

  return {
    eventData,
    mediaState,
    flowState,
    saving,
    hasDraftChanges,
    formatLastSaved,
    canPublish,
    handleFilesAdded,
    handleSetPrimary,
    handleRemoveMedia,
    handleReplaceMedia,
    updateEventData,
    saveDraft,
    handlePublish,
    handleCancel,
  };
}

export type CreateDraftStateApi = ReturnType<typeof useCreateDraftState>;
