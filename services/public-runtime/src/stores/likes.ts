import { createStore, produce } from 'solid-js/store';
import { fetchLikeStatus, fetchLikeStatusBatch } from '@/lib/api/likes';

export interface LikeState {
  liked: boolean;
  count: number;
}

const [likeStates, setLikeStates] = createStore<Record<string, LikeState>>({});
const inFlightSingle = new Map<string, Promise<LikeState | null>>();
const inFlightBatch = new Map<string, Promise<Record<string, LikeState>>>();

function buildInFlightKey(posterId: string, token?: string | null): string {
  return `${posterId}:${token ?? 'public'}`;
}

export function getLikeStates(): Record<string, LikeState> {
  return likeStates;
}

export function getLikeState(posterId: string): LikeState | undefined {
  return likeStates[posterId];
}

export function mergeLikeStates(next: Record<string, LikeState>): void {
  if (!Object.keys(next).length) return;
  setLikeStates(produce((state) => {
    for (const [id, value] of Object.entries(next)) {
      state[id] = value;
    }
  }));
}

export function setLikeState(posterId: string, state: LikeState | null): void {
  if (!state) {
    setLikeStates(produce((s) => {
      delete s[posterId];
    }));
  } else {
    setLikeStates(posterId, state);
  }
}

export function clearLikeStates(): void {
  setLikeStates(produce((state) => {
    for (const key of Object.keys(state)) {
      delete state[key];
    }
  }));
}

interface EnsureLikeStateOptions {
  force?: boolean;
}

export async function ensureLikeState(
  posterId: string,
  token?: string | null,
  options: EnsureLikeStateOptions = {}
): Promise<LikeState | null> {
  const existing = getLikeState(posterId);
  if (existing && !options.force) return existing;

  const inFlightKey = buildInFlightKey(posterId, token);
  const inFlight = inFlightSingle.get(inFlightKey);
  if (inFlight) return inFlight;

  const request = fetchLikeStatus(posterId, token)
    .then((state) => {
      setLikeState(posterId, state);
      return state;
    })
    .finally(() => {
      inFlightSingle.delete(inFlightKey);
    });

  inFlightSingle.set(inFlightKey, request);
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
  options: EnsureLikeStatesOptions = {}
): Promise<Record<string, LikeState>> {
  if (!posterIds.length) return {};
  const unique = Array.from(new Set(posterIds));
  const shouldFetch = options.shouldFetch ?? ((_, state) => !state);
  const missing = unique.filter((id) => shouldFetch(id, getLikeState(id)));
  if (!missing.length) return {};

  const limit = options.limit ?? missing.length;
  const batch = missing.slice(0, limit);
  const batchKey = `${token ?? 'public'}:${batch.slice().sort().join('|')}`;

  const existing = inFlightBatch.get(batchKey);
  if (existing) return existing;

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
      inFlightBatch.delete(batchKey);
    });

  inFlightBatch.set(batchKey, request);
  return request;
}
