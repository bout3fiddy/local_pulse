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
      lastDrafts = result;
      setDrafts(result);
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
