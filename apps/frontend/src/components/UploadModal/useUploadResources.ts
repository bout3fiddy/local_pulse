import { createResource } from 'solid-js';
import type { Resource } from 'solid-js';
import { getAccessToken } from '@/stores/auth';
import type { Draft } from '@/lib/api/drafts';
import { fetchDrafts } from '@/lib/api/drafts';
import type { UserPoster } from '@/lib/api/events';
import { fetchUserPosters } from '@/lib/api/events';

export interface UploadResources {
  drafts: Resource<Draft[]>;
  publishedPosters: Resource<UserPoster[]>;
  refetchDrafts: () => void;
  refetchPublishedPosters: () => void;
}

export function useUploadResources(
  open: () => boolean,
  isAuthenticated: () => boolean
): UploadResources {
  const [drafts, { refetch: refetchDrafts }] = createResource(
    () => open() && isAuthenticated(),
    async () => {
      try {
        return await fetchDrafts();
      } catch {
        return [];
      }
    },
    {
      initialValue: [],
    }
  );

  const [publishedPosters, { refetch: refetchPublishedPosters }] = createResource(
    () => {
      const token = getAccessToken();
      return open() && isAuthenticated() && token ? token : null;
    },
    async (token) => {
      try {
        return await fetchUserPosters(token);
      } catch {
        return [];
      }
    },
    {
      initialValue: [],
    }
  );

  return {
    drafts,
    publishedPosters,
    refetchDrafts,
    refetchPublishedPosters,
  };
}
