import { api } from './client';
import { buildAuthHeaders } from './auth';

export interface LikeStatusResponse {
  liked: boolean;
  count: number;
}

export interface RemoveLikeResponse {
  deleted: boolean;
  count: number;
}

export async function fetchLikeStatus(
  posterId: string,
  token?: string | null
): Promise<LikeStatusResponse> {
  return api.get<LikeStatusResponse>(`/events/${posterId}/like`, {
    headers: buildAuthHeaders(token ?? undefined),
  });
}

export async function toggleLike(
  posterId: string,
  token: string
): Promise<LikeStatusResponse> {
  return api.post<LikeStatusResponse>(`/events/${posterId}/like`, undefined, {
    headers: buildAuthHeaders(token),
  });
}

export async function removeLike(
  posterId: string,
  token: string
): Promise<RemoveLikeResponse> {
  return api.delete<RemoveLikeResponse>(`/events/${posterId}/like`, {
    headers: buildAuthHeaders(token),
  });
}
