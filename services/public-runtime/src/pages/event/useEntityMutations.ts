import type { Resource } from 'solid-js';
import type { EventDetail } from '@localpulse/api-contracts';
import type { EventEntityDraft } from '@localpulse/api-contracts';
import type { AddEntityPayload, EntityPatchPayload } from '@/lib/api/events';
import { addEntity, patchEntity, removeEntity } from '@/lib/api/events';
import { getAccessToken } from '@/stores/auth';
import { showError } from '@/lib/toast/runtime';

/**
 * Entity CRUD callbacks for the live event page's "People & Places" section
 * and entity sheets. Resolves `posterId` + auth token, runs the API call,
 * then refetches detail on success. Errors are toasted; callers can `await`
 * the returned promises but do not need to handle rejection themselves.
 */
export function useEntityMutations(args: {
  detail: Resource<EventDetail | null>;
  refetchDetail: (info?: unknown) => unknown;
}) {
  function withAuth<Ret>(
    errorFallback: string,
    fn: (posterId: string, token: string) => Promise<Ret>,
  ): Promise<void> {
    const pid = args.detail()?.poster.poster_id;
    const token = getAccessToken();
    if (!pid || !token) return Promise.resolve();
    return (async () => {
      try {
        await fn(pid, token);
        await args.refetchDetail();
      } catch (e) {
        showError(e instanceof Error ? e.message : errorFallback);
      }
    })();
  }

  const add = (entity: AddEntityPayload | EventEntityDraft) =>
    withAuth('Failed to add entity', (pid, token) => addEntity(pid, entity, token));

  const patch = (entityId: string | number, updated: EntityPatchPayload) =>
    withAuth('Failed to update entity', (pid, token) =>
      patchEntity(pid, entityId, updated, token),
    );

  const remove = (entityId: string | number) =>
    withAuth('Failed to remove entity', (pid, token) =>
      removeEntity(pid, entityId, token),
    );

  return { add, patch, remove };
}
