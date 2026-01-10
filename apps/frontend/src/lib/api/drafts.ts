import { api } from './client';
import { buildAuthHeaders } from './auth';
import { getAccessToken } from '@/stores/auth';

export interface Draft {
  id: string;
  user_email: string;
  image_storage_path: string | null;
  urls: string[] | null;
  ticket_url: string | null;
  location_hint: string | null;
  extra_context: string | null;
  status?: 'uploading' | 'processing' | 'ready' | 'failed';
  error_message?: string | null;
  metadata?: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface DraftInput {
  image_storage_path?: string | null;
  urls?: string[];
  ticket_url?: string | null;
  location_hint?: string | null;
  extra_context?: string | null;
  status?: Draft['status'];
  error_message?: string | null;
  metadata?: Record<string, unknown> | null;
}

interface DraftImageUrlResponse {
  signed_url: string;
  expires_in: number;
}

const SAFE_FILENAME_FALLBACK = 'upload';
const FILENAME_SEPARATOR_PATTERN = /[\\/]/;
const FILENAME_SANITIZE_PATTERN = /[^a-zA-Z0-9._-]/g;
const DEFAULT_UPLOAD_CONTENT_TYPE = 'application/octet-stream';

function parseMetadataFromBackend(metadata: unknown): Record<string, unknown> | null {
  if (!metadata) return null;
  if (typeof metadata === 'object' && !Array.isArray(metadata)) {
    return metadata as Record<string, unknown>;
  }
  if (typeof metadata === 'string') {
    const trimmed = metadata.trim();
    if (!trimmed || trimmed === '{}') return null;
    try {
      const parsed = JSON.parse(trimmed);
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
        return parsed as Record<string, unknown>;
      }
    } catch {
      return null;
    }
  }
  return null;
}

function normalizeDraft(draft: Draft): Draft {
  return {
    ...draft,
    metadata: parseMetadataFromBackend(draft.metadata),
  };
}

function requireAccessToken(): string {
  const token = getAccessToken();
  if (!token) {
    throw new Error('Not authenticated');
  }
  return token;
}

function sanitizeFilename(filename: string): string {
  const base = filename.split(FILENAME_SEPARATOR_PATTERN).pop() ?? SAFE_FILENAME_FALLBACK;
  const sanitized = base.replace(FILENAME_SANITIZE_PATTERN, '');
  if (!sanitized || sanitized === '.' || sanitized === '..') {
    return SAFE_FILENAME_FALLBACK;
  }
  return sanitized;
}

export async function fetchDrafts(): Promise<Draft[]> {
  const token = requireAccessToken();
  const drafts = await api.get<Draft[]>('/drafts', {
    headers: buildAuthHeaders(token),
  });
  return drafts.map(normalizeDraft);
}

export async function createDraft(input: DraftInput): Promise<Draft> {
  const token = requireAccessToken();
  const draft = await api.post<Draft>('/drafts', input, {
    headers: buildAuthHeaders(token),
  });
  return normalizeDraft(draft);
}

export async function updateDraft(id: string, input: DraftInput): Promise<Draft> {
  const token = requireAccessToken();
  const draft = await api.patch<Draft>(`/drafts/${id}`, input, {
    headers: buildAuthHeaders(token),
  });
  return normalizeDraft(draft);
}

export async function retryDraft(id: string): Promise<Draft> {
  const token = requireAccessToken();
  const draft = await api.post<Draft>(`/drafts/${id}/retry`, null, {
    headers: buildAuthHeaders(token),
  });
  return normalizeDraft(draft);
}

export async function deleteDraft(id: string): Promise<void> {
  const token = requireAccessToken();
  await api.delete<void>(`/drafts/${id}`, {
    headers: buildAuthHeaders(token),
  });
}

export async function uploadDraftImage(file: Blob, filename: string): Promise<string> {
  const token = requireAccessToken();
  const safeFilename = sanitizeFilename(filename);
  const contentType = file.type || DEFAULT_UPLOAD_CONTENT_TYPE;
  const uploadFile =
    file instanceof File && file.name === safeFilename
      ? file
      : new File([file], safeFilename, { type: contentType });

  const formData = new FormData();
  formData.append('file', uploadFile);

  const response = await api.upload<{ image_storage_path: string }>(
    '/drafts/image',
    formData,
    {
      headers: buildAuthHeaders(token),
    }
  );

  return response.image_storage_path;
}

export async function getDraftImageUrl(draftId: string): Promise<string> {
  const token = requireAccessToken();
  const response = await api.get<DraftImageUrlResponse>(`/drafts/${draftId}/image-url`, {
    headers: buildAuthHeaders(token),
  });

  return response.signed_url;
}
