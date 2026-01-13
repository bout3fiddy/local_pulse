import { api, ApiError } from './client';
import { buildAuthHeaders } from './auth';

export interface IngestionUploadResponse {
  poster_id: string;
}

export async function uploadIngestionMedia(
  formData: FormData,
  token: string
): Promise<IngestionUploadResponse> {
  try {
    return await api.upload<IngestionUploadResponse>('/ingestion/api/v1/upload', formData, {
      headers: buildAuthHeaders(token),
    });
  } catch (error) {
    throw normalizeUploadError(error, 'Upload failed');
  }
}

export async function fetchMediaBlob(url: string, errorMessage?: string): Promise<Blob> {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(errorMessage ?? 'Failed to fetch draft media');
  }
  return response.blob();
}

function normalizeUploadError(error: unknown, fallback: string): Error {
  if (error instanceof ApiError) {
    const detail = extractErrorDetail(error.body);
    return new Error(detail ?? error.message ?? fallback);
  }
  if (error instanceof Error) {
    return new Error(error.message || fallback);
  }
  return new Error(fallback);
}

function extractErrorDetail(body: unknown): string | null {
  if (typeof body === 'string' && body.trim().length > 0) {
    return body;
  }
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = (body as { detail?: unknown }).detail;
    if (typeof detail === 'string' && detail.trim().length > 0) {
      return detail;
    }
  }
  return null;
}
