import type { ArtistCredit, CuratorProfile, EventSummary } from '@/types/event';
import { api } from './client';
import { objectToQueryString, type ParamRecord } from '@/utils/url';

export interface ProfileEventsQuery {
  limit?: number;
  offset?: number;
}

export interface CuratorProfileResponse {
  curator: CuratorProfile;
  events: EventSummary[];
  count: number;
  has_more: boolean;
}

export interface ArtistProfileResponse {
  artist: Pick<ArtistCredit, 'name' | 'slug'>;
  events: EventSummary[];
  count: number;
  has_more: boolean;
}

export async function fetchCuratorProfile(
  curatorId: string,
  query: ProfileEventsQuery = {}
): Promise<CuratorProfileResponse> {
  const queryString = objectToQueryString(query as ParamRecord);
  return api.get<CuratorProfileResponse>(`/curators/${curatorId}${queryString}`);
}

export async function fetchArtistProfile(
  artistSlug: string,
  query: ProfileEventsQuery = {}
): Promise<ArtistProfileResponse> {
  const queryString = objectToQueryString(query as ParamRecord);
  return api.get<ArtistProfileResponse>(`/artists/${artistSlug}${queryString}`);
}
