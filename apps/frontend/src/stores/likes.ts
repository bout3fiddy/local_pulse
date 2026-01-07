import { createSignal } from 'solid-js';

export interface LikeState {
  liked: boolean;
  count: number;
}

const [likeStates, setLikeStates] = createSignal<Record<string, LikeState>>({});

export function getLikeStates(): Record<string, LikeState> {
  return likeStates();
}

export function getLikeState(posterId: string): LikeState | undefined {
  return likeStates()[posterId];
}

export function mergeLikeStates(next: Record<string, LikeState>): void {
  if (!Object.keys(next).length) return;
  setLikeStates((prev) => ({ ...prev, ...next }));
}

export function setLikeState(posterId: string, state: LikeState | null): void {
  setLikeStates((prev) => {
    if (!state) {
      if (!(posterId in prev)) return prev;
      const { [posterId]: _removed, ...rest } = prev;
      return rest;
    }
    return { ...prev, [posterId]: state };
  });
}

export function clearLikeStates(): void {
  setLikeStates({});
}
