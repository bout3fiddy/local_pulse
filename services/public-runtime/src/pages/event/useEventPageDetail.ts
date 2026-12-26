import { createResource, createSignal, type Resource } from 'solid-js';
import type { useParams } from '@solidjs/router';
import type { EventDetail } from '@localpulse/api-contracts';
import { ApiError } from '@/lib/api/client';
import { fetchEventDetailBySlug } from '@/lib/api/events';

/**
 * Data-fetching core of `EventPage`.
 * Owns the detail `createResource` and the `fetchError` signal surfaced by the empty-state view.
 */
export function useEventPageDetail(
  params: ReturnType<typeof useParams<{ eventSlug: string; citySlug?: string }>>,
) {
  const [fetchError, setFetchError] = createSignal<string | null>(null);

  const [detail, { refetch: refetchDetail }] = createResource(
    () => ({
      slug: params.eventSlug,
      citySlug: params.citySlug ?? null,
    }),
    async (input) => {
      if (!input.slug) return null;
      setFetchError(null);
      try {
        return await fetchEventDetailBySlug(input.slug, {
          citySlug: input.citySlug,
        });
      } catch (err) {
        // A 404 is a definitive "not found", not a retryable load failure.
        if (err instanceof ApiError && err.status === 404) return null;
        setFetchError(err instanceof Error ? err.message : 'Failed to load event');
        return null;
      }
    },
  );

  return {
    detail: detail as Resource<EventDetail | null>,
    refetchDetail,
    fetchError,
  };
}
