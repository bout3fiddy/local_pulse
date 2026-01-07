import type { UploadState } from './types';

export interface DraftPayload {
  urls: string[];
  ticket_url: string | null;
  location_hint: string | null;
  extra_context: string | null;
  image_storage_path: string | null;
}

export function buildDraftPayload(
  state: UploadState,
  imageStoragePath: string | null
): DraftPayload {
  return {
    urls: state.urls,
    ticket_url: state.ticketUrl || null,
    location_hint: state.locationHint || null,
    extra_context: state.extraContext || null,
    image_storage_path: imageStoragePath,
  };
}
