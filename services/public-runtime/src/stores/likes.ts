import { createStore, produce, reconcile } from 'solid-js/store';
import { fetchLikeStatus, fetchLikeStatusBatch } from '@/lib/api/likes';

export interface LikeState {
  liked: boolean;
  count: number;
}

const [likeStates, setLikeStates] = createStore<Record<string, LikeState>>({});
const inFlight = new Map<string, Promise<unknown>>();

export function getLikeStates(): Record<string, LikeState> {
  return likeStates;
}

export function getLikeState(posterId: string): LikeState | undefined {
  return likeStates[posterId];
}

export function mergeLikeStates(next: Record<string, LikeState>): void {
  if (!Object.keys(next).length) return;
  for (const [id, state] of Object.entries(next)) {
    setLikeStates(id, state);
  }
}

export function setLikeState(posterId: string, state: LikeState | null): void {
  if (!state) {
    setLikeStates(produce((s) => { delete s[posterId]; }));
    return;
  }
  setLikeStates(posterId, state);
}

export function clearLikeStates(): void {
  setLikeStates(reconcile({}));
}

/** Reset `liked` to false for every cached poster while preserving counts. */
export function resetLikedFlags(): void {
  setLikeStates(
    produce((s) => {
      for (const id of Object.keys(s)) {
        s[id]!.liked = false;
      }
    }),
  );
}

interface EnsureLikeStateOptions {
  force?: boolean;
}

export async function ensureLikeState(
  posterId: string,
  token?: string | null,
  options: EnsureLikeStateOptions = {},
): Promise<LikeState | null> {
  const existing = getLikeState(posterId);
  if (existing && !options.force) return existing;

  const key = `single:${posterId}:${token ?? 'public'}`;
  const pending = inFlight.get(key);
  if (pending) return pending as Promise<LikeState | null>;

  const request = fetchLikeStatus(posterId, token)
    .then((state) => {
      setLikeState(posterId, state);
      return state;
    })
    .finally(() => {
      inFlight.delete(key);
    });

  inFlight.set(key, request);
  return request;
}

interface EnsureLikeStatesOptions {
  limit?: number;
  shouldApply?: () => boolean;
  shouldFetch?: (posterId: string, state: LikeState | undefined) => boolean;
}

export async function ensureLikeStates(
  posterIds: string[],
  token?: string | null,
  options: EnsureLikeStatesOptions = {},
): Promise<Record<string, LikeState>> {
  if (!posterIds.length) return {};
  const unique = Array.from(new Set(posterIds));
  const shouldFetch = options.shouldFetch ?? ((_, state) => !state);
  const missing = unique.filter((id) => shouldFetch(id, getLikeState(id)));
  if (!missing.length) return {};

  const limit = options.limit ?? missing.length;
  const batch = missing.slice(0, limit);
  const key = `batch:${token ?? 'public'}:${batch.slice().sort().join('|')}`;

  const pending = inFlight.get(key);
  if (pending) return pending as Promise<Record<string, LikeState>>;

  const request = fetchLikeStatusBatch(batch, token)
    .then((response) => {
      if (options.shouldApply && !options.shouldApply()) {
        return {};
      }
      const next: Record<string, LikeState> = {};
      response.items.forEach((item) => {
        next[item.poster_id] = { liked: item.liked, count: item.count };
      });
      mergeLikeStates(next);
      return next;
    })
    .finally(() => {
      inFlight.delete(key);
    });

  inFlight.set(key, request);
  return request;
}
