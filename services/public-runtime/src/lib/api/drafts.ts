import { api } from './client';
import { requireAuthHeaders } from './session';
import {
  normalizeDraft,
  SAFE_FILENAME_FALLBACK,
  sanitizeFilename,
} from './draftNormalization';
import type { EventDraftData } from '@/types/eventDraft';

export interface Draft {
  id: string;
  user_email: string;
  urls: string[] | null;
  ticket_url: string | null;
  location_hint: string | null;
  extra_context: string | null;
  status?: 'uploading' | 'processing' | 'ready' | 'failed';
  error_message?: string | null;
  metadata?: Record<string, unknown> | null;
  // The CreateDraftPage form autosaves the full EventDraftData JSON here.
  event_data?: EventDraftData | null;
  // Signed URL to the full-resolution primary draft media (for lightbox / click-through).
  primary_media_url?: string | null;
  // Signed URL to the small 480px WebP thumb (for dashboard cards). Falls back
  // to the full-res URL when no preview was generated.
  primary_media_preview_url?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DraftMedia {
  id: string;
  draft_id: string;
  media_type: 'image' | 'video';
  storage_path: string;
  preview_path: string | null;
  sort_order: number;
  is_primary: boolean;
  media_url: string | null;
  preview_url: string | null;
}

export interface DraftInput {
  urls?: string[];
  ticket_url?: string | null;
  location_hint?: string | null;
  extra_context?: string | null;
  status?: Draft['status'];
  error_message?: string | null;
  metadata?: Record<string, unknown> | null;
  event_data?: EventDraftData | null;
}

export interface PublishDraftResult {
  status: string;
  poster_id: string;
  event_url: string;
  is_duplicate: boolean;
}

const DEFAULT_UPLOAD_CONTENT_TYPE = 'application/octet-stream';

export async function fetchDrafts(): Promise<Draft[]> {
  const drafts = await api.get<Draft[]>('/drafts', {
    headers: requireAuthHeaders(),
  });
  return drafts.map(normalizeDraft);
}

export async function fetchDraft(id: string): Promise<Draft> {
  const draft = await api.get<Draft>(`/drafts/${id}`, {
    headers: requireAuthHeaders(),
  });
  return normalizeDraft(draft);
}

export async function fetchDraftByPosterId(posterId: string): Promise<Draft> {
  const draft = await api.get<Draft>(`/drafts/by-poster/${encodeURIComponent(posterId)}`, {
    headers: requireAuthHeaders(),
  });
  return normalizeDraft(draft);
}

export async function createDraft(input: DraftInput): Promise<Draft> {
  const draft = await api.post<Draft>('/drafts', input, {
    headers: requireAuthHeaders(),
  });
  return normalizeDraft(draft);
}

export async function updateDraft(id: string, input: DraftInput): Promise<Draft> {
  const draft = await api.patch<Draft>(`/drafts/${id}`, input, {
    headers: requireAuthHeaders(),
  });
  return normalizeDraft(draft);
}

export async function retryDraft(id: string): Promise<Draft> {
  const draft = await api.post<Draft>(`/drafts/${id}/retry`, null, {
    headers: requireAuthHeaders(),
  });
  return normalizeDraft(draft);
}

/**
 * POST /api/drafts/{id}/publish — runs the synchronous PublishService
 * (validate JSON → safety → dedupe → store → return event URL).
 *
 * Returns the canonical event URL on success. The caller should navigate
 * the browser to ``result.event_url`` and toast a success message.
 */
export async function publishDraft(id: string): Promise<PublishDraftResult> {
  return api.post<PublishDraftResult>(`/drafts/${id}/publish`, null, {
    headers: requireAuthHeaders(),
  });
}

/**
 * Publish the draft whose `metadata.poster_id` matches `posterId`.
 *
 * The `/publish/preview/:posterId` route renders the live `EventPage` against
 * a poster that still lives behind a draft record; publishing from there
 * needs a reverse lookup from poster_id → draft_id before the standard
 * `publishDraft(draftId)` call.
 *
 * Delegates the lookup to the backend (`/api/drafts/by-poster/{posterId}`)
 * so drafts past the list-endpoint page limit are still publishable.
 */
export async function publishDraftByPosterId(
  posterId: string,
): Promise<PublishDraftResult> {
  const draft = await fetchDraftByPosterId(posterId);
  return publishDraft(draft.id);
}

export async function deleteDraft(id: string): Promise<void> {
  await api.delete<void>(`/drafts/${id}`, {
    headers: requireAuthHeaders(),
  });
}

export async function fetchDraftMedia(draftId: string): Promise<DraftMedia[]> {
  return api.get<DraftMedia[]>(`/drafts/${draftId}/media`, {
    headers: requireAuthHeaders(),
  });
}

export async function uploadDraftMedia(
  draftId: string,
  file: Blob,
  options: { media_type: DraftMedia['media_type']; sort_order: number; is_primary: boolean }
): Promise<DraftMedia> {
  const safeFilename = file instanceof File ? sanitizeFilename(file.name) : SAFE_FILENAME_FALLBACK;
  const contentType = file.type || DEFAULT_UPLOAD_CONTENT_TYPE;
  const uploadFile =
    file instanceof File && file.name === safeFilename
      ? file
      : new File([file], safeFilename, { type: contentType });

  const formData = new FormData();
  formData.append('file', uploadFile);
  formData.append('media_type', options.media_type);
  formData.append('sort_order', options.sort_order.toString());
  formData.append('is_primary', options.is_primary ? 'true' : 'false');

  return api.upload<DraftMedia>(`/drafts/${draftId}/media`, formData, {
    headers: requireAuthHeaders(),
  });
}

export interface DraftMediaSyncItem {
  id: string;
  sort_order: number;
  is_primary: boolean;
}

export async function syncDraftMedia(
  draftId: string,
  updates: DraftMediaSyncItem[]
): Promise<void> {
  await api.put<void>(`/drafts/${draftId}/media`, { media: updates }, {
    headers: requireAuthHeaders(),
  });
}

export async function deleteDraftMedia(draftId: string, mediaId: string): Promise<void> {
  await api.delete<void>(`/drafts/${draftId}/media/${mediaId}`, {
    headers: requireAuthHeaders(),
  });
}
