import { createEffect, createSignal, onCleanup } from 'solid-js';
import { useNavigate, useParams } from '@solidjs/router';
import { showError, showSuccess } from '@/lib/toast/runtime';
import { showErrorWithFallback } from '@/lib/toast/showErrorWithFallback';
import { validateMediaFile, validateMediaSelection } from '@/utils/fileValidation';
import { deleteDraftMedia, uploadDraftMedia, syncDraftMedia, fetchDraft } from '@/lib/api/drafts';
import { loadDraftMedia, extractDraftUrls } from '@/components/UploadModal/uploadStateUtils';
import type { UploadMediaItem, UploadState } from '@/components/UploadModal/types';
import {
  buildMediaItem,
  buildPrimaryState,
  resolvePrimaryMedia,
  revokeMediaPreview,
} from '@/components/UploadModal/uploadStateUtils';
import { buildUploadFormData, resolveUploadMedia } from '@/components/UploadModal/uploadHelpers';
import { uploadIngestionMedia } from '@/lib/api/uploads';
import { getAccessToken, useAuth } from '@/stores/auth';
import { useUploadMetadataDraftState } from '@/components/UploadModal/useUploadDrafts';

interface MediaState {
  media: UploadMediaItem[];
  primaryMediaId: string | null;
  croppedBlob: Blob | null;
}

interface FormState {
  locationHint: string;
  venuePlaceId: string | null;
  extraContext: string;
  urls: string[];
  ticketUrl: string;
}

interface FlowState {
  uploading: boolean;
  progress: number;
  error: string | null;
  posterId: string | null;
  draftId: string | null;
  imageStoragePath: string | null;
  draftStatus: 'uploading' | 'processing' | 'ready' | 'failed' | null;
  draftError: string | null;
  draftMetadata: Record<string, unknown> | null;
}

function toUploadState(media: MediaState, form: FormState, flow: FlowState): UploadState {
  return {
    ...media,
    ...form,
    ...flow,
    file: media.media.find((m) => m.isPrimary)?.file ?? null,
    previewUrl: media.media.find((m) => m.isPrimary)?.previewUrl ?? null,
  };
}

export function useUploadFlowState() {
  const navigate = useNavigate();
  const params = useParams<{ draftId?: string }>();

  const [mediaState, setMediaState] = createSignal<MediaState>({
    media: [],
    primaryMediaId: null,
    croppedBlob: null,
  });

  const [formState, setFormState] = createSignal<FormState>({
    locationHint: '',
    venuePlaceId: null,
    extraContext: '',
    urls: [],
    ticketUrl: '',
  });

  const [flowState, setFlowState] = createSignal<FlowState>({
    uploading: false,
    progress: 0,
    error: null,
    posterId: null,
    draftId: params.draftId ?? null,
    imageStoragePath: null,
    draftStatus: null,
    draftError: null,
    draftMetadata: null,
  });

  // Composite accessor for APIs that need the full UploadState
  const state = () => toUploadState(mediaState(), formState(), flowState());

  onCleanup(() => {
    mediaState().media.forEach(revokeMediaPreview);
  });

  // Hydrate state when editing an existing draft (gated on auth initialization)
  const auth = useAuth();
  let hydrated = false;
  createEffect(() => {
    if (!auth.initialized() || !auth.isAuthenticated()) return;
    const draftId = params.draftId;
    if (!draftId || hydrated) return;
    hydrated = true;

    void (async () => {
      try {
        const [draft, media] = await Promise.all([
          fetchDraft(draftId),
          loadDraftMedia(draftId),
        ]);
        const primaryMedia = media.find((m) => m.isPrimary) ?? media[0] ?? null;
        setMediaState({ media, primaryMediaId: primaryMedia?.id ?? null, croppedBlob: null });
        setFormState({
          locationHint: draft.location_hint ?? '',
          venuePlaceId: null,
          extraContext: draft.extra_context ?? '',
          urls: extractDraftUrls(draft.urls),
          ticketUrl: draft.ticket_url ?? '',
        });
        setFlowState((prev) => ({
          ...prev,
          draftStatus: draft.status ?? null,
          draftError: draft.error_message ?? null,
          draftMetadata: draft.metadata ?? null,
        }));
      } catch (err) {
        console.warn('Failed to hydrate draft:', err);
        showError('Failed to load draft');
      }
    })();
  });

  const draftState = useUploadMetadataDraftState({
    state,
    draftId: () => flowState().draftId,
    onUpdate: (updates) => {
      // Route updates to the right sub-signal
      const mediaKeys: (keyof MediaState)[] = ['media', 'primaryMediaId', 'croppedBlob'];
      const formKeys: (keyof FormState)[] = ['locationHint', 'venuePlaceId', 'extraContext', 'urls', 'ticketUrl'];

      const mediaUpdates: Partial<MediaState> = {};
      const formUpdates: Partial<FormState> = {};
      const flowUpdates: Partial<FlowState> = {};
      let hasMedia = false, hasForm = false, hasFlow = false;

      for (const [key, value] of Object.entries(updates)) {
        if (mediaKeys.includes(key as keyof MediaState)) {
          (mediaUpdates as Record<string, unknown>)[key] = value;
          hasMedia = true;
        } else if (formKeys.includes(key as keyof FormState)) {
          (formUpdates as Record<string, unknown>)[key] = value;
          hasForm = true;
        } else {
          (flowUpdates as Record<string, unknown>)[key] = value;
          hasFlow = true;
        }
      }

      if (hasMedia) setMediaState((prev) => ({ ...prev, ...mediaUpdates }));
      if (hasForm) setFormState((prev) => ({ ...prev, ...formUpdates }));
      if (hasFlow) setFlowState((prev) => ({ ...prev, ...flowUpdates }));
    },
    onDraftSaved: () => {},
    onPersistMedia: async (draftId: string) => {
      const current = mediaState();
      const updatedMedia = [...current.media];

      for (let i = 0; i < updatedMedia.length; i += 1) {
        const item = updatedMedia[i];
        if (item.draftMediaId || !item.file) continue;

        const uploaded = await uploadDraftMedia(draftId, item.file, {
          media_type: item.mediaType,
          sort_order: item.sortOrder,
          is_primary: item.isPrimary,
        });

        updatedMedia[i] = { ...item, draftMediaId: uploaded.id, storagePath: uploaded.storage_path };
      }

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
    },
  });

  const syncMediaState = (media: UploadMediaItem[], primaryMediaId: string | null) => {
    const primary = resolvePrimaryMedia(media, primaryMediaId);
    const updatedMedia = media.map((item, index) => ({
      ...item,
      sortOrder: index,
      isPrimary: primary ? item.id === primary.id : false,
    }));
    const nextPrimaryId = primary?.id ?? null;
    const primaryState = buildPrimaryState(updatedMedia, nextPrimaryId);
    return { updatedMedia, primaryState, nextPrimaryId };
  };

  const handleFilesAdded = (files: File[]) => {
    const current = mediaState();
    const selectionError = validateMediaSelection(
      files,
      current.media.length,
      current.media.filter((item) => item.mediaType === 'video').length,
    );
    if (selectionError) {
      setFlowState((prev) => ({ ...prev, error: selectionError }));
      return;
    }

    for (const file of files) {
      const error = validateMediaFile(file);
      if (error) {
        setFlowState((prev) => ({ ...prev, error }));
        return;
      }
    }

    const nextMedia = [
      ...current.media,
      ...files.map((file, index) => buildMediaItem(file, current.media.length + index)),
    ];
    const { updatedMedia, nextPrimaryId } = syncMediaState(nextMedia, current.primaryMediaId);
    setMediaState({ media: updatedMedia, primaryMediaId: nextPrimaryId, croppedBlob: current.croppedBlob });
    setFlowState((prev) => ({ ...prev, error: null }));
  };

  const handleSetPrimary = (mediaId: string) => {
    const current = mediaState();
    const { updatedMedia, nextPrimaryId } = syncMediaState(current.media, mediaId);
    setMediaState({ media: updatedMedia, primaryMediaId: nextPrimaryId, croppedBlob: null });
    setFlowState((prev) => ({ ...prev, error: null }));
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
    setMediaState({ media: updatedMedia, primaryMediaId: nextPrimaryId, croppedBlob: null });
    setFlowState((prev) => ({ ...prev, error: null }));
  };

  const handleReplaceMedia = (mediaId: string, file: File) => {
    const error = validateMediaFile(file);
    if (error) {
      setFlowState((prev) => ({ ...prev, error }));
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
    setMediaState({ media: updatedMedia, primaryMediaId: current.primaryMediaId, croppedBlob: null });
    setFlowState((prev) => ({ ...prev, error: null }));
  };

  const updateField = <K extends keyof UploadState>(key: K, value: UploadState[K]) => {
    const mediaKeys = ['media', 'primaryMediaId', 'croppedBlob'];
    const formKeys = ['locationHint', 'venuePlaceId', 'extraContext', 'urls', 'ticketUrl'];

    if (mediaKeys.includes(key)) {
      setMediaState((prev) => ({ ...prev, [key]: value }));
    } else if (formKeys.includes(key)) {
      setFormState((prev) => ({ ...prev, [key]: value } as FormState));
    } else {
      setFlowState((prev) => ({ ...prev, [key]: value } as FlowState));
    }
  };

  const updateLocation = (value: string, placeId: string | null) => {
    setFormState((prev) => ({ ...prev, locationHint: value, venuePlaceId: placeId }));
  };

  const addUrl = (url: string) => {
    setFormState((prev) => ({ ...prev, urls: [...prev.urls, url] }));
  };

  const removeUrl = (index: number) => {
    setFormState((prev) => ({ ...prev, urls: prev.urls.filter((_, i) => i !== index) }));
  };

  const handleProcess = async () => {
    const currentMedia = mediaState();
    if (currentMedia.media.length === 0) {
      showError('Please add at least one poster image');
      return;
    }

    setFlowState((prev) => ({ ...prev, uploading: true, error: null }));

    try {
      const token = getAccessToken();
      if (!token) {
        showError('Please sign in to upload');
        setFlowState((prev) => ({ ...prev, uploading: false }));
        return;
      }

      const current = state();
      const resolved = await resolveUploadMedia(current);
      const formData = buildUploadFormData(current, resolved, current.draftId ?? undefined);
      await uploadIngestionMedia(formData, token);

      setFlowState((prev) => ({ ...prev, uploading: false }));
      showSuccess('Processing your poster...');
      void navigate('/publish');
    } catch (err) {
      setFlowState((prev) => ({ ...prev, uploading: false }));
      showErrorWithFallback(err, 'Upload failed', showError);
    }
  };

  const handleCancel = () => {
    mediaState().media.forEach(revokeMediaPreview);
    void navigate('/publish');
  };

  return {
    state,
    mediaState,
    formState,
    flowState,
    draftState,
    handleFilesAdded,
    handleSetPrimary,
    handleRemoveMedia,
    handleReplaceMedia,
    updateField,
    updateLocation,
    addUrl,
    removeUrl,
    handleProcess,
    handleCancel,
  };
}
