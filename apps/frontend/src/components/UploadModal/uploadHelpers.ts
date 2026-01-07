import type { UploadState } from './types';

interface UploadImageOptions {
  previewErrorMessage?: string;
}

export async function resolveUploadImageBlob(
  state: UploadState,
  options: UploadImageOptions = {}
): Promise<Blob | File> {
  let imageBlob: Blob | File | null = state.croppedBlob || state.file;

  if (!imageBlob && state.previewUrl && state.imageStoragePath) {
    const response = await fetch(state.previewUrl);
    if (!response.ok) {
      const message = options.previewErrorMessage ?? 'Failed to fetch draft image';
      throw new Error(message);
    }
    imageBlob = await response.blob();
  }

  if (!imageBlob) {
    throw new Error('No image to upload');
  }

  return imageBlob;
}

export function buildUploadFormData(
  state: UploadState,
  imageBlob: Blob | File,
  draftId?: string
): FormData {
  const formData = new FormData();
  formData.append('file', imageBlob, state.file?.name || 'poster.jpg');

  if (state.urls.length > 0) {
    formData.append('user_provided_urls', JSON.stringify(state.urls));
  }
  if (state.ticketUrl) {
    formData.append('ticketing_url', state.ticketUrl);
  }
  if (state.locationHint) {
    formData.append('location_hint', state.locationHint);
  }
  if (state.venuePlaceId) {
    formData.append('venue_place_id', state.venuePlaceId);
  }
  if (state.extraContext) {
    formData.append('extra_context', state.extraContext);
  }
  if (draftId) {
    formData.append('draft_id', draftId);
  }

  return formData;
}
