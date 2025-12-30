import type { EventsResponse, EventsQuery, EventDetail, FilterOptions } from '@/types/event';
import { api } from './client';
import { objectToQueryString, type ParamRecord } from '@/utils/url';

export async function fetchEvents(query: EventsQuery = {}): Promise<EventsResponse> {
  const queryString = objectToQueryString(query as unknown as ParamRecord);
  return api.get<EventsResponse>(`/events${queryString}`);
}

export async function fetchEventDetail(posterId: string): Promise<EventDetail | null> {
  return api.get<EventDetail>(`/events/${posterId}`);
}

export async function fetchFilterOptions(): Promise<FilterOptions> {
  return api.get<FilterOptions>('/filters');
}

export interface CanEditResponse {
  can_edit: boolean;
  reason: string;
}

export interface SavePulseScriptResponse {
  status: 'success' | 'error';
  poster_id: string;
}

export async function checkCanEdit(posterId: string, token: string): Promise<CanEditResponse> {
  return api.get<CanEditResponse>(`/poster/${posterId}/can-edit`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
}

export async function savePulseScript(
  posterId: string,
  content: string,
  token: string
): Promise<SavePulseScriptResponse> {
  return api.put<SavePulseScriptResponse>(
    `/events/${posterId}/pulse-script`,
    { compiled_pulse_script: content },
    {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    }
  );
}

export interface UserPoster {
  poster_id: string;
  poster_url: string;
  title: string | null;
  venue_name: string | null;
  event_date: string | null;
  status: string;
  created_at: string;
}

export async function fetchUserPosters(token: string): Promise<UserPoster[]> {
  return api.get<UserPoster[]>('/my-posters', {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
}

export interface DeletePosterResponse {
  status: 'success';
  poster_id: string;
}

export async function deleteUserPoster(posterId: string, token: string): Promise<DeletePosterResponse> {
  return api.delete<DeletePosterResponse>(`/poster/${posterId}`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
}
