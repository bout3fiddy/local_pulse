import { createEffect, createSignal } from 'solid-js';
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
    previous.image_storage_path === next.image_storage_path &&
    areStringArraysEqual(previous.urls, next.urls) &&
    previous.ticket_url === next.ticket_url &&
    previous.location_hint === next.location_hint &&
    previous.extra_context === next.extra_context &&
    (previous.status ?? null) === (next.status ?? null) &&
    (previous.error_message ?? null) === (next.error_message ?? null) &&
    areMetadataEqual(previous.metadata, next.metadata) &&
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

function hasSameDraftIdentity(previousDrafts: Draft[], nextDrafts: Draft[]): boolean {
  if (previousDrafts.length !== nextDrafts.length) return false;
  for (let i = 0; i < previousDrafts.length; i += 1) {
    if (previousDrafts[i] !== nextDrafts[i]) return false;
  }
  return true;
}

export function useUploadResources(
  open: () => boolean,
  isAuthenticated: () => boolean
): UploadResources {
  let lastDrafts: Draft[] = [];
  let lastPosters: UserPoster[] = [];
  let draftRequest = 0;
  let postersRequest = 0;
  let pendingDraftRefetch = false;
  let pendingPosterRefetch = false;

  const [drafts, setDrafts] = createSignal<Draft[]>([]);
  const [draftsLoading, setDraftsLoading] = createSignal(false);
  const [publishedPosters, setPublishedPosters] = createSignal<UserPoster[]>([]);
  const [publishedLoading, setPublishedLoading] = createSignal(false);

  const canFetchDrafts = () => open() && isAuthenticated();
  const getPosterToken = () => {
    const token = getAccessToken();
    return open() && isAuthenticated() && token ? token : null;
  };

  const fetchDraftsData = async () => {
    if (!canFetchDrafts()) {
      pendingDraftRefetch = true;
      return;
    }

    const requestId = ++draftRequest;
    setDraftsLoading(true);
    pendingDraftRefetch = false;

    try {
      const result = await fetchDrafts();
      if (requestId !== draftRequest) return;
      const mergedDrafts = mergeDraftsWithStableReferences(lastDrafts, result);
      if (!hasSameDraftIdentity(lastDrafts, mergedDrafts)) {
        lastDrafts = mergedDrafts;
        setDrafts(mergedDrafts);
      }
    } catch {
      if (requestId !== draftRequest) return;
      setDrafts(lastDrafts);
    } finally {
      if (requestId === draftRequest) {
        setDraftsLoading(false);
      }
    }
  };

  const fetchPublishedPostersData = async () => {
    const token = getPosterToken();
    if (!token) {
      pendingPosterRefetch = true;
      return;
    }

    const requestId = ++postersRequest;
    setPublishedLoading(true);
    pendingPosterRefetch = false;

    try {
      const result = await fetchUserPosters(token);
      if (requestId !== postersRequest) return;
      lastPosters = result;
      setPublishedPosters(result);
    } catch {
      if (requestId !== postersRequest) return;
      setPublishedPosters(lastPosters);
    } finally {
      if (requestId === postersRequest) {
        setPublishedLoading(false);
      }
    }
  };

  createEffect(() => {
    if (!canFetchDrafts()) {
      return;
    }
    if (pendingDraftRefetch) {
      pendingDraftRefetch = false;
    }
    void fetchDraftsData();
  });

  createEffect(() => {
    if (!getPosterToken()) {
      return;
    }
    if (pendingPosterRefetch) {
      pendingPosterRefetch = false;
    }
    void fetchPublishedPostersData();
  });

  return {
    drafts,
    draftsLoading,
    publishedPosters,
    publishedLoading,
    refetchDrafts: fetchDraftsData,
    refetchPublishedPosters: fetchPublishedPostersData,
  };
}
