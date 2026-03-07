import type { Accessor, Setter } from 'solid-js';
import { showError, showInfo } from '@/lib/toast/runtime';
import { requireTokenOrToast } from '@/lib/api/session';
import { showErrorWithFallback } from '@/lib/toast/showErrorWithFallback';
import { createDraft, updateDraft } from '@/lib/api/drafts';
import { ApiError, uploadIngestionMedia } from '@/lib/api';
import type { UploadState } from './types';
import { buildUploadFormData, resolveUploadMedia } from './uploadHelpers';
import { buildDraftPayload } from './draftHelpers';

export interface UploadProcessActionsOptions {
  state: Accessor<UploadState>;
  setState: Setter<UploadState>;
  persistDraftMedia: (draftId: string) => Promise<void>;
  refetchDrafts: () => void;
  handleClose: () => void;
}

export function useUploadProcessActions(options: UploadProcessActionsOptions) {
  const startBackgroundUpload = async (
    draftId: string,
    token: string,
    uploadState: UploadState | null = null
  ) => {
    try {
      const currentState = uploadState ?? options.state();
      const resolvedMedia = await resolveUploadMedia(currentState, {
        previewErrorMessage: 'Failed to fetch draft media',
      });
      const formData = buildUploadFormData(currentState, resolvedMedia, draftId);

      await uploadIngestionMedia(formData, token);
      options.refetchDrafts();
    } catch (err) {
      if (err instanceof ApiError && err.status === 499) {
        return;
      }
      if (err instanceof ApiError && err.status === 408) {
        showInfo('Upload is taking longer than expected. We’ll keep processing in the background.');
        options.refetchDrafts();
        return;
      }
      const message = showErrorWithFallback(err, 'Background upload failed', showError);
      try {
        await updateDraft(draftId, { status: 'failed', error_message: message });
        if (options.state().draftId === draftId) {
          options.setState((prev) => ({ ...prev, draftStatus: 'failed', draftError: message }));
        }
      } catch (secondaryErr) {
        console.warn('Failed to update draft status after upload failure:', secondaryErr);
      }
    }
  };

  const handleProcess = async () => {
    const token = requireTokenOrToast('upload posters');
    if (!token) return;

    let draftId = options.state().draftId;
    try {
      if (!draftId) {
        const draftData = buildDraftPayload(options.state(), options.state().imageStoragePath);
        const draft = await createDraft({ ...draftData, status: 'processing' });
        draftId = draft.id;
        options.setState((prev) => ({ ...prev, draftId: draft.id, draftStatus: 'processing' }));
      }

      await options.persistDraftMedia(draftId);

      const draftData = buildDraftPayload(options.state(), options.state().imageStoragePath);
      await updateDraft(draftId, { ...draftData, status: 'processing', error_message: null });
      options.setState((prev) => ({ ...prev, draftStatus: 'processing', draftError: null }));

      const uploadState = options.state();
      void startBackgroundUpload(draftId, token, uploadState);

      showInfo("We're extracting event details - we'll let you know when it's ready");
      options.refetchDrafts();
      options.handleClose();
    } catch (err) {
      const message = showErrorWithFallback(err, 'Failed to start processing', showError);
      if (draftId) {
        options.setState((prev) => ({ ...prev, draftStatus: 'failed', draftError: message }));
      }
    }
  };

  return {
    handleProcess,
    startBackgroundUpload,
  };
}
