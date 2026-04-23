import {
  API_PATHS,
  type LikeBatchResponse,
  type LikeStatus,
} from '@localpulse/api-contracts';
import { api } from './client';
import { authHeadersFromOptionalToken, requireAuthHeadersFromToken } from './session';

export async function fetchLikeStatus(
  posterId: string,
  token?: string | null
): Promise<LikeStatus> {
  return api.get<LikeStatus>(API_PATHS.events.like(posterId), {
    headers: authHeadersFromOptionalToken(token),
  });
}

export async function toggleLike(
  posterId: string,
  token: string
): Promise<LikeStatus> {
  return api.post<LikeStatus>(API_PATHS.events.like(posterId), undefined, {
    headers: requireAuthHeadersFromToken(token),
  });
}

export async function fetchLikeStatusBatch(
  posterIds: string[],
  token?: string | null
): Promise<LikeBatchResponse> {
  return api.post<LikeBatchResponse>(
    API_PATHS.events.likesBatch,
    { poster_ids: posterIds },
    { headers: authHeadersFromOptionalToken(token) }
  );
}
