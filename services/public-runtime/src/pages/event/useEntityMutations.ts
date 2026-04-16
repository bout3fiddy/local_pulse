import type { Resource } from 'solid-js';
import type { EventDetail } from '@/types/event';
import type { EventEntityDraft } from '@/types/eventDraft';
import {
  addEntity,
  patchEntity,
  removeEntity,
  type AddEntityPayload,
  type EntityPatchPayload,
} from '@/lib/api/events';
import { getAccessToken } from '@/stores/auth';
import { showError } from '@/lib/toast/runtime';

/**
 * Entity CRUD callbacks for the live event page's "People & Places" section
 * and entity sheets. Each method resolves the current `posterId` + auth
 * token, calls the API, and triggers `refetchDetail()` on success. Errors
 * are toasted; callers can `await` the returned promise but do not need to
 * handle rejection themselves.
 */
export function useEntityMutations(args: {
  detail: Resource<EventDetail | null>;
  refetchDetail: (info?: unknown) => unknown;
}) {
  function resolveAuth(entityId?: string | number | null) {
    const pid = args.detail()?.poster.poster_id;
    const token = getAccessToken();
    if (!pid || !token) return null;
    if (entityId !== undefined && !entityId) return null;
    return { posterId: pid, token };
  }

  async function add(entity: AddEntityPayload | EventEntityDraft): Promise<void> {
    const auth = resolveAuth();
    if (!auth) return;
    try {
      await addEntity(auth.posterId, entity, auth.token);
      await args.refetchDetail();
    } catch (e) {
      showError(e instanceof Error ? e.message : 'Failed to add entity');
    }
  }

  async function patch(
    entityId: string | number,
    updated: EntityPatchPayload,
  ): Promise<void> {
    const auth = resolveAuth(entityId);
    if (!auth) return;
    try {
      await patchEntity(auth.posterId, entityId, updated, auth.token);
      await args.refetchDetail();
    } catch (e) {
      showError(e instanceof Error ? e.message : 'Failed to update entity');
    }
  }

  async function remove(entityId: string | number): Promise<void> {
    const auth = resolveAuth(entityId);
    if (!auth) return;
    try {
      await removeEntity(auth.posterId, entityId, auth.token);
      await args.refetchDetail();
    } catch (e) {
      showError(e instanceof Error ? e.message : 'Failed to remove entity');
    }
  }

  return { add, patch, remove };
}
