import { createResource } from 'solid-js';
import type { Accessor } from 'solid-js';
import { getAccessToken } from '@/stores/auth';
import type { Draft } from '@/lib/api/drafts';
import { fetchDrafts } from '@/lib/api/drafts';
import type { UserPoster } from '@/lib/api/events';
import { fetchUserPosters } from '@/lib/api/events';

export interface UploadResources {
  drafts: Accessor<Draft[]>;
  draftsLoading: Accessor<boolean>;
  publishedPosters: Accessor<UserPoster[]>;
  publishedLoading: Accessor<boolean>;
  refetchDrafts: () => void;
  refetchPublishedPosters: () => void;
}

function areStringArraysEqual(
  previous: string[] | null | undefined,
  next: string[] | null | undefined
): boolean {
  if (!previous && !next) return true;
  if (!previous || !next) return false;
  if (previous.length !== next.length) return false;
  for (let i = 0; i < previous.length; i += 1) {
    if (previous[i] !== next[i]) return false;
  }
  return true;
}

function areMetadataEqual(
  previous: Draft['metadata'] | null | undefined,
  next: Draft['metadata'] | null | undefined
): boolean {
  return JSON.stringify(previous ?? null) === JSON.stringify(next ?? null);
}

function areDraftsEqual(previous: Draft, next: Draft): boolean {
  return (
    previous.id === next.id &&
    previous.user_email === next.user_email &&
    areStringArraysEqual(previous.urls, next.urls) &&
    previous.ticket_url === next.ticket_url &&
    previous.location_hint === next.location_hint &&
    previous.extra_context === next.extra_context &&
    (previous.status ?? null) === (next.status ?? null) &&
    (previous.error_message ?? null) === (next.error_message ?? null) &&
    areMetadataEqual(previous.metadata, next.metadata) &&
    (previous.primary_media_url ?? null) === (next.primary_media_url ?? null) &&
    previous.created_at === next.created_at &&
    previous.updated_at === next.updated_at
  );
}

function mergeDraftsWithStableReferences(previousDrafts: Draft[], nextDrafts: Draft[]): Draft[] {
  if (previousDrafts.length === 0 || nextDrafts.length === 0) {
    return nextDrafts;
  }

  const previousById = new Map(previousDrafts.map((draft) => [draft.id, draft]));
  return nextDrafts.map((draft) => {
    const existing = previousById.get(draft.id);
    if (existing && areDraftsEqual(existing, draft)) {
      return existing;
    }
    return draft;
  });
}

export function useUploadResources(
  open: () => boolean,
  isAuthenticated: () => boolean
): UploadResources {
  let lastDrafts: Draft[] = [];

  const draftsSourceKey = (): true | false => {
    if (!open() || !isAuthenticated()) return false;
    return true;
  };

  const postersSourceKey = (): string | false => {
    const token = getAccessToken();
    if (!open() || !isAuthenticated() || !token) return false;
    return token;
  };

  const [draftsResource, { refetch: refetchDraftsResource }] = createResource(
    draftsSourceKey,
    async (): Promise<Draft[]> => {
      const result = await fetchDrafts();
      const merged = mergeDraftsWithStableReferences(lastDrafts, result);
      lastDrafts = merged;
      return merged;
    },
    { initialValue: [] as Draft[] }
  );

  const [postersResource, { refetch: refetchPostersResource }] = createResource(
    postersSourceKey,
    async (token: string): Promise<UserPoster[]> => {
      return fetchUserPosters(token);
    },
    { initialValue: [] as UserPoster[] }
  );

  return {
    drafts: () => draftsResource.latest ?? [],
    draftsLoading: () => draftsResource.loading,
    publishedPosters: () => postersResource.latest ?? [],
    publishedLoading: () => postersResource.loading,
    refetchDrafts: () => void refetchDraftsResource(),
    refetchPublishedPosters: () => void refetchPostersResource(),
  };
}
