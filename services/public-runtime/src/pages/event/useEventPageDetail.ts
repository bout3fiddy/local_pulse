import { createResource, createSignal, type Resource } from 'solid-js';
import type { useParams } from '@solidjs/router';
import type { EventDetail } from '@localpulse/api-contracts';
import { fetchEventDetail, fetchEventDetailBySlug } from '@/lib/api/events';
import { checkCanEdit } from '@/lib/api';
import { getAccessToken, useAuth } from '@/stores/auth';

/**
 * Data-fetching core of `EventPage`.
 *
 * Owns the detail `createResource` (slug OR posterId route), the `canEdit`
 * resource, the one-shot `skipCache` flag used after in-place edits, and the
 * `fetchError` signal surfaced by the empty-state view.
 *
 * The parent reads `detail()` / `refetchDetail()` / `setSkipCache(true)` to
 * drive the page; the hook owns the subscriptions.
 */
export function useEventPageDetail(
  params: ReturnType<typeof useParams<{ eventSlug: string; citySlug?: string; posterId?: string }>>,
) {
  const { isAuthenticated } = useAuth();
  const [skipCache, setSkipCache] = createSignal(false);
  const [fetchError, setFetchError] = createSignal<string | null>(null);

  const [detail, { refetch: refetchDetail }] = createResource(
    () => ({
      slug: params.eventSlug,
      citySlug: params.citySlug ?? null,
      posterId: params.posterId ?? null,
      token: getAccessToken() || undefined,
    }),
    async (input) => {
      if (!input.slug && !input.posterId) return null;
      setFetchError(null);
      try {
        // `skipCache` is consumed once then reset so the next navigation uses
        // the cache again — this pattern is what keeps post-save refetches
        // fresh without making every load go to the origin.
        const cache = skipCache() ? ('no-store' as const) : undefined;
        setSkipCache(false);
        if (input.posterId) {
          return await fetchEventDetail(
            input.posterId,
            input.token,
            cache ? { cache } : undefined,
          );
        }
        return await fetchEventDetailBySlug(input.slug, {
          citySlug: input.citySlug,
          token: input.token,
          cache,
        });
      } catch (err) {
        setFetchError(err instanceof Error ? err.message : 'Failed to load event');
        return null;
      }
    },
  );

  // `canEdit` returns false for unauthenticated users without a round-trip;
  // authenticated users hit `/posters/:id/can-edit` which is cheap and cached.
  const [canEdit] = createResource(
    () => {
      const d = detail();
      if (!d || !isAuthenticated()) return null;
      const token = getAccessToken();
      return token ? { posterId: d.poster.poster_id, token } : null;
    },
    async (input) => {
      if (!input) return false;
      try {
        return (await checkCanEdit(input.posterId, input.token)).can_edit;
      } catch {
        return false;
      }
    },
    { initialValue: false },
  );

  return {
    detail: detail as Resource<EventDetail | null>,
    refetchDetail,
    canEdit,
    setSkipCache,
    fetchError,
  };
}
