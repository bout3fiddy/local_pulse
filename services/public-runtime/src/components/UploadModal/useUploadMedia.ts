import { batch, createSignal } from 'solid-js';
import type { Accessor, Setter } from 'solid-js';
import { showError } from '@/lib/toast/runtime';
import { deleteDraftMedia, syncDraftMedia, uploadDraftMedia } from '@/lib/api/drafts';
import { validateMediaFile, validateMediaSelection } from '@/utils/fileValidation';
import { createEventSlug, closeEventHash, openEventHash } from '@/utils/event';
import type { EventSummary } from '@/types/event';
import type { FlowStep, UploadMediaItem, UploadState } from './types';
import {
  buildMediaItem,
  buildPrimaryState,
  resolvePrimaryMedia,
  revokeMediaPreview,
} from './uploadStateUtils';

// --- File Picker ---

export interface FilePickerControls {
  registerFileInput: (el: HTMLInputElement) => void;
  triggerFilePicker: () => void;
  handleFileInputChange: (event: Event) => void;
}

// --- Preview State ---

export interface PreviewStateControls {
  previewEvent: Accessor<EventSummary | null>;
  previewDraftId: Accessor<string | null>;
  setPreviewEvent: Setter<EventSummary | null>;
  setPreviewDraftId: Setter<string | null>;
  openPreview: (event: EventSummary, draftId?: string | null) => void;
  closePreview: () => void;
  resetPreview: () => void;
}

// --- Media Actions ---

export interface UploadMediaOptions {
  state: Accessor<UploadState>;
  setState: Setter<UploadState>;
  setStep: Setter<FlowStep | 'upload'>;
  getStep: Accessor<FlowStep | 'upload'>;
  setUploadReturnStep: Setter<FlowStep | null>;
}

export interface UploadMediaControls extends FilePickerControls, PreviewStateControls {
  getPrimaryMedia: (current?: UploadState) => UploadMediaItem | null;
  syncMediaState: (
    media: UploadMediaItem[],
    primaryMediaId: string | null
  ) => {
    updatedMedia: UploadMediaItem[];
    primaryState: Pick<UploadState, 'primaryMediaId' | 'file' | 'previewUrl' | 'imageStoragePath'>;
    nextPrimaryId: string | null;
  };
  ensureDraftMediaPrimary: (
    media: UploadMediaItem[],
    primaryMediaId: string | null
  ) => {
    updatedMedia: UploadMediaItem[];
    primaryState: Pick<UploadState, 'primaryMediaId' | 'file' | 'previewUrl' | 'imageStoragePath'>;
  };
  handleFilesAdded: (files: File[]) => void;
  handleSetPrimaryMedia: (mediaId: string) => void;
  handleRemoveMedia: (mediaId: string) => void;
  handleMoveMedia: (mediaId: string, direction: 'backward' | 'forward') => void;
  handleChangeImage: () => void;
  handleEditImage: () => void;
  persistDraftMedia: (draftId: string) => Promise<void>;
}

export function useUploadMedia(options: UploadMediaOptions): UploadMediaControls {
  // --- Preview State ---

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

  // --- Media Actions ---

  const getPrimaryMedia = (current?: UploadState) => {
    const snapshot = current ?? options.state();
    return resolvePrimaryMedia(snapshot.media, snapshot.primaryMediaId);
  };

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

  const ensureDraftMediaPrimary = (
    media: UploadMediaItem[],
    primaryMediaId: string | null
  ): {
    updatedMedia: UploadMediaItem[];
    primaryState: Pick<UploadState, 'primaryMediaId' | 'file' | 'previewUrl' | 'imageStoragePath'>;
  } => {
    const syncable = media.filter((item) => item.draftMediaId);
    if (syncable.length === 0 || syncable.some((item) => item.isPrimary)) {
      return { updatedMedia: media, primaryState: buildPrimaryState(media, primaryMediaId) };
    }

    const fallbackId = syncable[0].id;
    const updatedMedia = media.map((item) => ({
      ...item,
      isPrimary: item.id === fallbackId,
    }));
    return { updatedMedia, primaryState: buildPrimaryState(updatedMedia, fallbackId) };
  };

  const handleFilesAdded = (files: File[]) => {
    const current = options.state();
    const selectionError = validateMediaSelection(
      files,
      current.media.length,
      current.media.filter((item) => item.mediaType === 'video').length
    );
    if (selectionError) {
      options.setState((prev) => ({ ...prev, error: selectionError }));
      return;
    }

    for (const file of files) {
      const error = validateMediaFile(file);
      if (error) {
        options.setState((prev) => ({ ...prev, error }));
        return;
      }
    }

    const nextMedia = [
      ...current.media,
      ...files.map((file, index) => buildMediaItem(file, current.media.length + index)),
    ];

    const { updatedMedia, primaryState } = syncMediaState(nextMedia, current.primaryMediaId);
    const primaryChanged = primaryState.primaryMediaId !== current.primaryMediaId;

    options.setState((prev) => ({
      ...prev,
      media: updatedMedia,
      ...primaryState,
      croppedBlob: primaryChanged ? null : prev.croppedBlob,
      error: null,
    }));
  };

  const handleSetPrimaryMedia = (mediaId: string) => {
    const current = options.state();
    const { updatedMedia, primaryState } = syncMediaState(current.media, mediaId);
    options.setState((prev) => ({
      ...prev,
      media: updatedMedia,
      ...primaryState,
      croppedBlob: null,
      error: null,
    }));
  };

  const handleRemoveMedia = (mediaId: string) => {
    const current = options.state();
    const removed = current.media.find((item) => item.id === mediaId);
    if (removed) {
      revokeMediaPreview(removed);
      if (removed.draftMediaId && current.draftId) {
        void deleteDraftMedia(current.draftId, removed.draftMediaId).catch(() => {
          showError('Failed to remove draft media. Please try again.');
        });
      }
    }

    const nextMedia = current.media.filter((item) => item.id !== mediaId);
    const { updatedMedia, primaryState } = syncMediaState(nextMedia, current.primaryMediaId);

    options.setState((prev) => ({
      ...prev,
      media: updatedMedia,
      ...primaryState,
      croppedBlob: primaryState.primaryMediaId === prev.primaryMediaId ? prev.croppedBlob : null,
      error: null,
    }));
  };

  const handleMoveMedia = (mediaId: string, direction: 'backward' | 'forward') => {
    const current = options.state();
    const currentIndex = current.media.findIndex((item) => item.id === mediaId);
    if (currentIndex < 0) return;

    const nextIndex = direction === 'backward' ? currentIndex - 1 : currentIndex + 1;
    if (nextIndex < 0 || nextIndex >= current.media.length) return;

    const nextMedia = [...current.media];
    const [moved] = nextMedia.splice(currentIndex, 1);
    nextMedia.splice(nextIndex, 0, moved);

    const { updatedMedia, primaryState } = syncMediaState(nextMedia, current.primaryMediaId);

    options.setState((prev) => ({
      ...prev,
      media: updatedMedia,
      ...primaryState,
      croppedBlob: primaryState.primaryMediaId === prev.primaryMediaId ? prev.croppedBlob : null,
      error: null,
    }));
  };

  const handleChangeImage = () => {
    options.setUploadReturnStep(options.getStep() as FlowStep);
    options.setStep('upload');
  };

  const handleEditImage = () => {
    const primary = getPrimaryMedia();
    if (primary?.mediaType === 'image' && primary.previewUrl) {
      options.setStep('crop');
      return;
    }
    options.setUploadReturnStep(options.getStep() as FlowStep);
    options.setStep('upload');
  };

  const persistDraftMedia = async (draftId: string) => {
    const current = options.state();
    let updatedMedia = [...current.media];
    let primaryMediaId = current.primaryMediaId;

    const applyMediaState = () => {
      const { updatedMedia: normalizedMedia, primaryState } = syncMediaState(
        updatedMedia,
        primaryMediaId
      );

      const { updatedMedia: syncMedia, primaryState: syncPrimaryState } = ensureDraftMediaPrimary(
        normalizedMedia,
        primaryState.primaryMediaId
      );

      updatedMedia = syncMedia;
      primaryMediaId = syncPrimaryState.primaryMediaId;

      options.setState((prev) => ({
        ...prev,
        media: syncMedia,
        ...syncPrimaryState,
      }));

      return syncMedia;
    };

    for (let i = 0; i < updatedMedia.length; i += 1) {
      const item = updatedMedia[i];
      if (item.draftMediaId || !item.file) {
        continue;
      }

      const uploaded = await uploadDraftMedia(draftId, item.file, {
        media_type: item.mediaType,
        sort_order: item.sortOrder,
        is_primary: item.isPrimary,
      });

      updatedMedia[i] = {
        ...item,
        draftMediaId: uploaded.id,
        storagePath: uploaded.storage_path,
      };

      applyMediaState();
    }

    const syncMedia = applyMediaState();

    const syncPayload = syncMedia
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

  // --- File Picker ---

  let fileInputRef: HTMLInputElement | undefined;

  const registerFileInput = (el: HTMLInputElement) => {
    fileInputRef = el;
  };

  const triggerFilePicker = () => {
    fileInputRef?.click();
  };

  const handleFileInputChange = (event: Event) => {
    const input = event.target as HTMLInputElement;
    const files = Array.from(input.files ?? []);
    if (files.length > 0) {
      handleFilesAdded(files);
    }
    input.value = '';
  };

  return {
    // Preview state
    previewEvent,
    previewDraftId,
    setPreviewEvent,
    setPreviewDraftId,
    openPreview,
    closePreview,
    resetPreview,
    // Media actions
    getPrimaryMedia,
    syncMediaState,
    ensureDraftMediaPrimary,
    handleFilesAdded,
    handleSetPrimaryMedia,
    handleRemoveMedia,
    handleMoveMedia,
    handleChangeImage,
    handleEditImage,
    persistDraftMedia,
    // File picker
    registerFileInput,
    triggerFilePicker,
    handleFileInputChange,
  };
}
